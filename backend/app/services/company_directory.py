"""The national company directory (``models.company_directory``).

* ``import_from_colleges`` drafts profiles from what the colleges have already
  recorded - only the public fields, never notes, packages, MoUs or contacts -
  and fills gaps in existing profiles without overwriting anything curated.
* ``search`` / ``detail`` are what students read: published profiles only,
  joined at read time to the TechRadar's findings, the opportunity scan's
  verified openings, and (for a student with a college) whether their own
  college has the company on its books.
"""

import re
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional
from urllib.parse import urlsplit

from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.college import College
from app.models.company import Company, CompanyRole
from app.models.company_directory import CompanyProfile, DirectoryUnlock
from app.models.drive import Drive
from app.models.job_lead import JobPosting
from app.models.student import Student
from app.core.timeutil import local_today
from app.services import entitlements, tech_radar
from app.services.tech_radar import company_key

#: Profile field <- the college ``Company`` column it may be drafted from.
#: Deliberately short: everything else on a college's row is that college's.
FROM_COLLEGES = {
    "sector": "sector",
    "products_services": "products_services",
    "locations": "location",
    "size": "size",
    "website": "website",
    "tech_stack": "tech_stack",
    "careers_url": "careers_url",
    "engineering_blog_url": "engineering_blog_url",
}

#: Fields the owner edits, with their length limits.
EDITABLE = {
    "name": 200, "sector": 120, "about": 2000, "products_services": 2000, "headquarters": 160,
    "locations": 1000, "size": 60, "tech_stack": 1000, "website": 500, "careers_url": 500,
    "engineering_blog_url": 500,
}
LINK_FIELDS = ("website", "careers_url", "engineering_blog_url")

#: Official recruitment channels a profile may list, in the order students see
#: them. The careers page itself is ``careers_url``; these are the rest.
CHANNEL_KINDS = {
    "campus_programme": "Campus / fresher hiring programme",
    "job_portal": "Official application portal",
    "internship": "Internship programme",
    "social": "Official careers social page",
    "email": "Official recruitment email",
    "fraud_notice": "Fraud warning from the company",
}
MAX_CHANNELS = 12
#: Free mail providers: an "official" recruitment address there is how the
#: fake-offer scams work, so it is refused whatever the company's domain.
FREE_MAIL = {"gmail.com", "yahoo.com", "yahoo.co.in", "outlook.com", "hotmail.com", "rediffmail.com",
             "live.com", "icloud.com", "proton.me", "protonmail.com", "aol.com", "zoho.com", "ymail.com"}
_EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$")
_SECOND_LEVEL = {"co", "com", "ac", "org", "net", "gov", "edu", "res"}

OPENINGS_DAYS = 60
PAGE_SIZE = 24


def _clip(value: Optional[str], limit: int) -> Optional[str]:
    text = (value or "").strip()
    return text[:limit] or None


def _college_companies(db: Session) -> list[Company]:
    return (db.query(Company)
            .join(College, College.id == Company.college_id)
            .filter(College.is_active.is_(True),
                    Company.review_status.is_(None) | (Company.review_status == "approved"))
            .all())


def import_from_colleges(db: Session, user_id: Optional[int] = None) -> dict:
    """Draft a profile for every employer on an active college's books that has
    none, and fill empty fields of existing ones. Where colleges disagree, the
    value most of them recorded wins. Never overwrites a field already set, and
    never publishes: the owner reviews drafts first."""
    groups: dict[str, list[Company]] = {}
    for c in _college_companies(db):
        key = company_key(c.name)
        if key:
            groups.setdefault(key, []).append(c)

    existing = {p.company_key: p for p in db.query(CompanyProfile)
                .filter(CompanyProfile.company_key.in_(list(groups) or ["-"]))}
    created = filled = 0
    for key, rows in groups.items():
        profile = existing.get(key)
        if profile is None:
            name = Counter(r.name.strip() for r in rows).most_common(1)[0][0]
            profile = CompanyProfile(company_key=key, name=name[:200], status="draft", source="colleges",
                                     updated_by_id=user_id)
            db.add(profile)
            created += 1
        elif profile.status == "hidden":
            continue
        changed = False
        for field, column in FROM_COLLEGES.items():
            if getattr(profile, field):
                continue
            values = Counter(v.strip() for v in (getattr(r, column) for r in rows) if v and v.strip())
            if values:
                setattr(profile, field, values.most_common(1)[0][0][:EDITABLE[field]])
                changed = True
        if changed and key in existing:
            filled += 1
    db.commit()
    return {"created": created, "filled": filled, "employers": len(groups)}


def registrable_domain(host_or_url: Optional[str]) -> Optional[str]:
    """``careers.infosys.com`` -> ``infosys.com``; ``www.tcs.co.in`` -> ``tcs.co.in``.
    Good enough to tell the company's own domain from someone else's; not a
    public-suffix list."""
    text = (host_or_url or "").strip().lower()
    if not text:
        return None
    host = urlsplit(text).hostname if "://" in text else text.split("/")[0]
    parts = [p for p in (host or "").split(".") if p]
    if len(parts) < 2:
        return None
    if len(parts) >= 3 and len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def clean_channels(raw, website: Optional[str], *, strict: bool = True) -> tuple[list[dict], list[str]]:
    """Validate recruitment channels. Returns ``(channels, problems)``.

    A link must be http(s). An email must be on the company's own domain (the
    website's) and never on a free mail provider - those are the two things
    that separate an official address from a fake-offer scam. With
    ``strict`` the caller refuses on any problem (the owner's form); without
    it, bad entries are dropped quietly (an AI draft)."""
    own = registrable_domain(website)
    out, problems, seen = [], [], set()
    for i, item in enumerate(raw if isinstance(raw, list) else []):
        if not isinstance(item, dict):
            continue
        n = i + 1
        kind = str(item.get("kind") or "").strip()
        if kind not in CHANNEL_KINDS:
            problems.append(f"Channel {n}: choose what kind of channel it is.")
            continue
        label = _clip(item.get("label"), 80) or CHANNEL_KINDS[kind]
        note = _clip(item.get("note"), 200)
        entry = {"kind": kind, "label": label}
        if kind == "email":
            email = (item.get("email") or item.get("url") or "").strip().lower().removeprefix("mailto:")
            domain = email.rsplit("@", 1)[-1] if "@" in email else ""
            if not _EMAIL.match(email):
                problems.append(f"Channel {n}: that isn't an email address.")
                continue
            if domain in FREE_MAIL:
                problems.append(f"Channel {n}: {domain} is a free mail provider, not the company's own address.")
                continue
            if not own or registrable_domain(domain) != own:
                problems.append(f"Channel {n}: an official email must be on the company's own domain"
                                + (f" ({own})." if own else " - add its website first."))
                continue
            entry["email"], dedupe = email[:200], email
        else:
            url = (item.get("url") or "").strip()
            if not url.lower().startswith(("http://", "https://")) or len(url) > 500:
                problems.append(f"Channel {n}: links must start with http:// or https://.")
                continue
            entry["url"], dedupe = url, url.rstrip("/").lower()
        if dedupe in seen:
            continue
        seen.add(dedupe)
        if note:
            entry["note"] = note
        out.append(entry)
    if len(out) > MAX_CHANNELS:
        problems.append(f"List at most {MAX_CHANNELS} channels.")
        out = out[:MAX_CHANNELS]
    order = list(CHANNEL_KINDS)
    out.sort(key=lambda c: order.index(c["kind"]))
    return out, (problems if strict else [])


def apply_fields(profile: CompanyProfile, data: dict) -> None:
    """Set the editable fields present in ``data`` (already validated)."""
    for field, limit in EDITABLE.items():
        if field in data:
            value = _clip(data[field], limit)
            if field == "name" and not value:
                continue
            setattr(profile, field, value)


def to_admin(p: CompanyProfile) -> dict:
    out = to_public(p)
    out.update({"company_key": p.company_key, "status": p.status, "source": p.source, "sources": p.sources or [],
                "ai_drafted_at": p.ai_drafted_at.isoformat() if p.ai_drafted_at else None,
                "updated_at": p.updated_at.isoformat() if p.updated_at else None})
    return out


def to_public(p: CompanyProfile) -> dict:
    return {"id": p.id, **{f: getattr(p, f) for f in EDITABLE},
            "recruitment_channels": p.recruitment_channels or [],
            # What a genuine recruitment email from them ends in - the
            # profile's "stay safe" note.
            "official_domain": registrable_domain(p.website)}


def _summary(p: CompanyProfile) -> dict:
    """The card on the directory's list: enough to choose, not the whole page."""
    about = p.about or p.products_services
    return {"id": p.id, "name": p.name, "sector": p.sector, "headquarters": p.headquarters,
            "locations": p.locations, "about": (about[:220] + "…") if about and len(about) > 220 else about,
            "has_careers_page": bool(p.careers_url)}


def search(db: Session, *, q: Optional[str] = None, sector: Optional[str] = None,
           location: Optional[str] = None, offset: int = 0, limit: int = PAGE_SIZE) -> dict:
    query = db.query(CompanyProfile).filter(CompanyProfile.status == "published")
    if q and q.strip():
        like = f"%{q.strip()[:60]}%"
        query = query.filter(or_(CompanyProfile.name.ilike(like), CompanyProfile.sector.ilike(like),
                                 CompanyProfile.products_services.ilike(like),
                                 CompanyProfile.tech_stack.ilike(like), CompanyProfile.about.ilike(like)))
    if sector and sector.strip():
        query = query.filter(func.lower(CompanyProfile.sector) == sector.strip().lower())
    if location and location.strip():
        like = f"%{location.strip()[:60]}%"
        query = query.filter(or_(CompanyProfile.locations.ilike(like), CompanyProfile.headquarters.ilike(like)))
    total = query.count()
    rows = query.order_by(func.lower(CompanyProfile.name)).offset(max(offset, 0)).limit(limit).all()
    return {"total": total, "offset": offset, "items": [_summary(p) for p in rows]}


def sectors(db: Session) -> list[dict]:
    rows = (db.query(CompanyProfile.sector, func.count(CompanyProfile.id))
            .filter(CompanyProfile.status == "published", CompanyProfile.sector.isnot(None))
            .group_by(CompanyProfile.sector).all())
    merged: Counter = Counter()
    label: dict[str, str] = {}
    for name, n in rows:
        k = name.strip().lower()
        if k:
            merged[k] += n
            label.setdefault(k, name.strip())
    return [{"sector": label[k], "count": n} for k, n in sorted(merged.items(), key=lambda kv: (-kv[1], kv[0]))]


def openings_for(db: Session, key: str, limit: int = 10, now: Optional[datetime] = None) -> list[dict]:
    """Verified openings from the opportunity scan at this employer. Postings
    carry only a company name, so they are matched by the same normalised key."""
    since = (now or datetime.utcnow()) - timedelta(days=OPENINGS_DAYS)
    # No name prefilter in SQL: aliases ("TCS" for Tata Consultancy Services)
    # only match after normalising. Two months of a ~25-a-day scan is small.
    rows = (db.query(JobPosting)
            .filter(JobPosting.verified.is_(True), JobPosting.discovered_at >= since)
            .order_by(JobPosting.discovered_at.desc()).limit(3000).all())
    out = []
    for p in rows:
        if company_key(p.company_name) != key:
            continue
        out.append({"id": p.id, "role_title": p.role_title, "lead_type": p.lead_type, "location": p.location,
                    "compensation": p.compensation, "source_name": p.source_name, "source_url": p.source_url,
                    "posted_at": p.posted_at.isoformat() if p.posted_at else None, "posted_label": p.posted_label})
        if len(out) >= limit:
            break
    return out


def on_campus(db: Session, student: Student, key: str) -> Optional[dict]:
    """Whether the student's own college works with this employer, and what is
    open there - only counts, and only the student's own college."""
    if student.college_id is None:
        return None
    rows = [c for c in db.query(Company).filter(
                Company.college_id == student.college_id,
                Company.review_status.is_(None) | (Company.review_status == "approved"))
            if company_key(c.name) == key]
    if not rows:
        return None
    ids = [c.id for c in rows]
    roles = (db.query(func.count(CompanyRole.id))
             .filter(CompanyRole.company_id.in_(ids), CompanyRole.status.in_(("open", "on_hold"))).scalar())
    drives = (db.query(func.count(Drive.id))
              .filter(Drive.company_id.in_(ids), Drive.drive_date >= datetime.utcnow() - timedelta(days=1)).scalar())
    return {"company_id": rows[0].id, "open_roles": roles or 0, "upcoming_drives": drives or 0}


FEATURE = "company_profile"


def access(db: Session, student: Student, today: Optional[date] = None) -> dict:
    """This month's company-profile allowance: plan, used, limit, resets_on."""
    today = today or local_today()
    plan = entitlements.plan_of(db, student, today)["plan"]
    return {"plan": plan, "used": entitlements.used_this_month(db, student, FEATURE, today),
            "limit": entitlements.FEATURES[FEATURE][1][plan],
            "resets_on": entitlements._next_month(today).isoformat()}


def opened_this_month(db: Session, student: Student, today: Optional[date] = None) -> set[int]:
    month = (today or local_today()).replace(day=1)
    return {pid for (pid,) in db.query(DirectoryUnlock.profile_id)
            .filter(DirectoryUnlock.student_id == student.id, DirectoryUnlock.month == month)}


def open_profile(db: Session, profile: CompanyProfile, student: Student, today: Optional[date] = None) -> dict:
    """The full profile if the student opened it already this month or has
    allowance left (which this spends); otherwise the list card, marked locked,
    with why. What their own college does with the company is theirs either way."""
    today = today or local_today()
    month = today.replace(day=1)
    already = (db.query(DirectoryUnlock.id)
               .filter(DirectoryUnlock.student_id == student.id, DirectoryUnlock.profile_id == profile.id,
                       DirectoryUnlock.month == month).first())
    if not already:
        try:
            entitlements.check(db, student, FEATURE, today)
        except entitlements.QuotaExceeded as exc:
            return {**_summary(profile), "locked": True, "message": str(exc),
                    "access": access(db, student, today),
                    "on_campus": on_campus(db, student, profile.company_key)}
        try:
            db.add(DirectoryUnlock(student_id=student.id, profile_id=profile.id, month=month))
            db.commit()
        except IntegrityError:  # opened twice at once: one row, one use
            db.rollback()
    return {
        **to_public(profile),
        "locked": False,
        "access": access(db, student, today),
        "developments": tech_radar.for_company(db, profile.name, limit=6),
        "openings": openings_for(db, profile.company_key),
        "on_campus": on_campus(db, student, profile.company_key),
    }
