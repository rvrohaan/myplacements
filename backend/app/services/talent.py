"""The open recruiter portal: who can be found, searching them, opening a profile.

**The pool** is students who switched on "Let recruiters find me", whose
account is live, and - for a college's student - whose college allows it.
Leaving the pool takes effect at once, even for a company that already opened
the profile: the student's consent is checked on every read, not remembered.

**Search** is by skill. A search result is a card - degree, year, college,
skills with how far each is backed - without name or contact details. Opening
the full profile (name, email, resume, skills and evidence) uses one of the
company's monthly profile views; once opened, it stays open for that company,
so a second look, or a colleague's, is free.

**Skill trust** follows the ladder the rest of the app uses: a skill backed by
completed training or a verified achievement counts in full, one the college
entered at 0.85, the student's own word at 0.7.

What a company's plan buys is profile views, nothing else: ranking never reads
a plan, the company's or the student's.
"""

from datetime import date
from typing import Optional

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.timeutil import local_today
from app.models.achievement import Achievement
from app.models.college import College
from app.models.entitlement import FREE, GOLD, PREMIUM, RANK, PlanGrant
from app.models.hiring import APPROVED, HiringOrg, ProfileUnlock, ShortlistEntry
from app.models.student import Student
from app.models.student_skill import OFFICER, STUDENT, TRAINING
from app.models.user import User
from app.services import passport, skills as skills_svc

#: Full profiles a company may open each month, by plan.
PROFILE_VIEWS = {FREE: 10, PREMIUM: 100, GOLD: 400}
#: What a company plan costs. Checkout (services.payments) charges exactly these.
PRICES_INR = {FREE: {"year": 0, "month": 0}, PREMIUM: {"year": 29999, "month": 2999},
              GOLD: {"year": 79999, "month": 7999}}
_LABEL = {FREE: "Free", PREMIUM: "Premium", GOLD: "Gold"}

VERIFIED, COLLEGE, SELF = "verified", "college", "self"
_LEVEL = {TRAINING: VERIFIED, OFFICER: COLLEGE, STUDENT: SELF}
WEIGHT = {VERIFIED: 1.0, COLLEGE: 0.85, SELF: 0.7}
_ORDER = {VERIFIED: 0, COLLEGE: 1, SELF: 2}

MAX_RESULTS = 50


class ViewsExhausted(Exception):
    """The month's profile views are spent. The message is for the employer."""


# --- Plans --------------------------------------------------------------------


def _month_start(today: date) -> date:
    return today.replace(day=1)


def _next_month(today: date) -> date:
    return date(today.year + (today.month == 12), today.month % 12 + 1, 1)


def plan_of(db: Session, org: HiringOrg, today: Optional[date] = None) -> dict:
    """{"plan", "source", "ends_on"} - the company's best grant in force."""
    today = today or local_today()
    best = None
    for g in (db.query(PlanGrant)
              .filter(PlanGrant.org_id == org.id, PlanGrant.revoked_at.is_(None), PlanGrant.starts_on <= today,
                      or_(PlanGrant.ends_on.is_(None), PlanGrant.ends_on >= today))):
        key = (RANK.get(g.plan, 0), g.ends_on or date.max)
        if best is None or key > (RANK.get(best.plan, 0), best.ends_on or date.max):
            best = g
    if best is None:
        return {"plan": FREE, "source": None, "ends_on": None}
    return {"plan": best.plan, "source": "personal", "ends_on": best.ends_on.isoformat() if best.ends_on else None}


def views_used(db: Session, org: HiringOrg, today: Optional[date] = None) -> int:
    today = today or local_today()
    return (db.query(func.count(ProfileUnlock.id))
            .filter(ProfileUnlock.org_id == org.id, ProfileUnlock.month == _month_start(today)).scalar()) or 0


def plan_summary(db: Session, org: HiringOrg, today: Optional[date] = None) -> dict:
    from app.services import payments

    today = today or local_today()
    current = plan_of(db, org, today)
    buyer = payments.Buyer(org=org)
    return {
        **current,
        "label": _LABEL[current["plan"]],
        "views": {"used": views_used(db, org, today), "limit": PROFILE_VIEWS[current["plan"]]},
        "resets_on": _next_month(today).isoformat(),
        "plans": [{"plan": p, "label": _LABEL[p], "price_inr": PRICES_INR[p], "profile_views": PROFILE_VIEWS[p]}
                  for p in (FREE, PREMIUM, GOLD)],
        "checkout": payments.offers(db, buyer, today),
        "purchases": payments.purchases(db, buyer),
    }


# --- The pool -----------------------------------------------------------------


def college_allows(db: Session, student: Student) -> bool:
    if student.college_id is None:
        return True
    college = db.get(College, student.college_id)
    return bool(college and college.is_active and college.allow_open_recruiters)


def in_pool(db: Session, student: Student) -> bool:
    return bool(student.open_to_recruiters and student.user and student.user.is_active
                and college_allows(db, student))


def pool(db: Session):
    return (db.query(Student)
            .join(User, User.id == Student.user_id)
            .outerjoin(College, College.id == Student.college_id)
            .filter(Student.open_to_recruiters.is_(True), User.is_active.is_(True),
                    or_(Student.college_id.is_(None),
                        and_(College.allow_open_recruiters.is_(True), College.is_active.is_(True)))))


def _skills_of(db: Session, students: list[Student]) -> dict[int, dict[str, dict]]:
    """student id -> normalised skill -> {"label", "level"}, at its strongest backing."""
    ids = [s.id for s in students]
    rows = skills_svc.grouped_many(db, ids)
    out: dict[int, dict[str, dict]] = {}
    for s in students:
        mine: dict[str, dict] = {}
        for e in rows.get(s.id, []):
            mine[e["skill"]] = {"label": e["label"], "level": _LEVEL.get(e["sources"][0]["source"], SELF)}
        if not mine:
            # A student with no rows yet: their free-text skills, at their word.
            for raw in (s.skills or "").split(","):
                if raw.strip():
                    mine.setdefault(skills_svc.normalise(raw), {"label": raw.strip(), "level": SELF})
        out[s.id] = mine
    # A verified achievement backs the skills it lists.
    if ids:
        for a in (db.query(Achievement.student_id, Achievement.skills)
                  .filter(Achievement.student_id.in_(ids), Achievement.status == "verified")):
            for raw in a.skills or []:
                key = skills_svc.normalise(str(raw))
                if not key:
                    continue
                entry = out[a.student_id].setdefault(key, {"label": str(raw).strip(), "level": VERIFIED})
                entry["level"] = VERIFIED
    return out


def _matches(wanted: str, have: str) -> bool:
    """"python" finds "python" and "python 3"; "react" finds "react.js"."""
    if wanted == have:
        return True
    tokens = have.replace(".", " ").replace("/", " ").replace("-", " ").split()
    return wanted in tokens or have.startswith(wanted + " ") or have.startswith(wanted + ".")


def _fit(wanted: list[str], mine: dict[str, dict]) -> tuple[Optional[int], list[str], list[str]]:
    if not wanted:
        return None, [], []
    total, matched, missing = 0.0, [], []
    for w in wanted:
        best = None
        for key, e in mine.items():
            if _matches(w, key) and (best is None or WEIGHT[e["level"]] > WEIGHT[best["level"]]):
                best = e
        if best:
            total += WEIGHT[best["level"]]
            matched.append(best["label"])
        else:
            missing.append(w)
    return round(100 * total / len(wanted)), matched, missing


def _unlocked_ids(db: Session, org: HiringOrg, ids: list[int]) -> set[int]:
    if not ids:
        return set()
    return {r[0] for r in db.query(ProfileUnlock.student_id)
            .filter(ProfileUnlock.org_id == org.id, ProfileUnlock.student_id.in_(ids))}


def _card(s: Student, mine: dict[str, dict], college: Optional[str], unlocked: bool,
          shortlisted: bool, fit: tuple) -> dict:
    score, matched, missing = fit
    matched_set = {m.lower() for m in matched}
    ordered = sorted(mine.values(), key=lambda e: (e["label"].lower() not in matched_set,
                                                   _ORDER[e["level"]], e["label"].lower()))
    return {
        "id": s.id,
        # Name and contact only once the profile is opened.
        "name": s.full_name if unlocked else None,
        "programme": s.programme,
        "branch": s.branch,
        "graduation_year": s.batch_year,
        "college": college,
        "skills": [{"label": e["label"], "level": e["level"]} for e in ordered[:15]],
        "skill_count": len(mine),
        "verified_skills": sum(1 for e in mine.values() if e["level"] == VERIFIED),
        "match": score,
        "matched": matched,
        "missing": missing,
        "has_resume": bool(s.resume_url),
        "unlocked": unlocked,
        "shortlisted": shortlisted,
    }


def search(db: Session, org: HiringOrg, *, skills: list[str], text: str = "", programme: str = "",
           college: str = "", graduation_from: Optional[int] = None, graduation_to: Optional[int] = None,
           verified_only: bool = False) -> dict:
    q = pool(db)
    if programme.strip():
        like = f"%{programme.strip()}%"
        q = q.filter(or_(Student.programme.ilike(like), Student.branch.ilike(like)))
    if college.strip():
        # pool() already joins College. "Independent" finds students with no college.
        name = college.strip()
        if name.lower() == "independent":
            q = q.filter(Student.college_id.is_(None))
        else:
            q = q.filter(College.name.ilike(f"%{name}%"))
    if graduation_from:
        q = q.filter(Student.batch_year >= graduation_from)
    if graduation_to:
        q = q.filter(Student.batch_year <= graduation_to)
    students = q.limit(2000).all()

    wanted = [skills_svc.normalise(x) for x in skills if x.strip()][:10]
    text = text.strip().lower()
    mine_by = _skills_of(db, students)
    colleges = {c.id: c.name for c in db.query(College).filter(
        College.id.in_({s.college_id for s in students if s.college_id}))} if students else {}

    scored = []
    for s in students:
        mine = mine_by.get(s.id, {})
        if verified_only:
            mine = {k: e for k, e in mine.items() if e["level"] == VERIFIED}
        fit = _fit(wanted, mine)
        if wanted and not fit[1]:
            continue
        if text and not (text in (s.branch or "").lower() or text in (s.programme or "").lower()
                         or text in (colleges.get(s.college_id) or "").lower()
                         or any(text in k for k in mine)):
            continue
        scored.append((s, mine, fit))
    scored.sort(key=lambda t: (-(t[2][0] or 0), -sum(1 for e in t[1].values() if e["level"] == VERIFIED),
                               -len(t[1]), t[0].id))
    top = scored[:MAX_RESULTS]
    ids = [s.id for s, _, _ in top]
    unlocked = _unlocked_ids(db, org, ids)
    listed = {r[0] for r in db.query(ShortlistEntry.student_id)
              .filter(ShortlistEntry.org_id == org.id, ShortlistEntry.student_id.in_(ids))} if ids else set()
    return {
        "total": len(scored),
        "results": [_card(s, mine, colleges.get(s.college_id), s.id in unlocked, s.id in listed, fit)
                    for s, mine, fit in top],
    }


# --- Opening a profile ----------------------------------------------------------


def open_profile(db: Session, org: HiringOrg, student: Student, user: User,
                 today: Optional[date] = None) -> dict:
    """The full profile, using a profile view the first time this company opens
    it. The caller has checked the student is in the pool; the caller commits."""
    today = today or local_today()
    unlock = (db.query(ProfileUnlock)
              .filter(ProfileUnlock.org_id == org.id, ProfileUnlock.student_id == student.id).first())
    if unlock is None:
        plan = plan_of(db, org, today)["plan"]
        limit = PROFILE_VIEWS[plan]
        if views_used(db, org, today) >= limit:
            resets = _next_month(today)
            hint = next((f" {_LABEL[p]} includes {PROFILE_VIEWS[p]} a month." for p in (PREMIUM, GOLD)
                         if RANK[p] > RANK[plan]), "")
            raise ViewsExhausted(
                f"You've opened this month's {limit} profiles on the {_LABEL[plan]} plan. "
                f"Profiles you've already opened stay open; new ones resume on {resets.day} {resets.strftime('%b')}."
                + hint)
        db.add(ProfileUnlock(org_id=org.id, student_id=student.id, user_id=user.id, month=_month_start(today)))
        db.flush()

    base = passport.build(db, student)
    mine = _skills_of(db, [student])[student.id]
    base["skills"] = sorted(({"label": e["label"], "level": e["level"], "evidence": None} for e in mine.values()),
                            key=lambda e: (_ORDER[e["level"]], e["label"].lower()))
    base["id"] = student.id
    base["email"] = student.user.email if student.user else None
    base["programme"] = student.programme
    # The student opted in to being found on the strength of their resume and
    # skills, so those are always part of it; CGPA and other links follow their
    # passport choices.
    links = dict(base.get("links") or {})
    if student.resume_url:
        links["resume"] = student.resume_url
    base["links"] = links
    entry = (db.query(ShortlistEntry)
             .filter(ShortlistEntry.org_id == org.id, ShortlistEntry.student_id == student.id).first())
    base["shortlisted"] = entry is not None
    base["note"] = entry.note if entry else None
    return base


def shortlist(db: Session, org: HiringOrg) -> list[dict]:
    rows = (db.query(ShortlistEntry).filter(ShortlistEntry.org_id == org.id)
            .order_by(ShortlistEntry.created_at.desc()).all())
    students = {s.id: s for s in db.query(Student).filter(Student.id.in_([r.student_id for r in rows]))} if rows else {}
    colleges = {c.id: c.name for c in db.query(College).filter(
        College.id.in_({s.college_id for s in students.values() if s.college_id}))} if students else {}
    out = []
    for r in rows:
        s = students.get(r.student_id)
        available = bool(s and in_pool(db, s))
        out.append({
            "student_id": r.student_id,
            "available": available,
            # A student who has left the pool keeps nothing on show here.
            "name": s.full_name if available else None,
            "programme": s.programme if available else None,
            "branch": s.branch if available else None,
            "graduation_year": s.batch_year if available else None,
            # None for a student with no college, so "available" tells the two apart.
            "college": colleges.get(s.college_id) if available else None,
            "note": r.note,
            "added_at": r.created_at.isoformat(),
        })
    return out


def org_out(db: Session, org: HiringOrg) -> dict:
    return {"id": org.id, "name": org.name, "email_domain": org.email_domain, "website": org.website,
            "status": org.status, "review_note": org.review_note,
            "approved": org.status == APPROVED}
