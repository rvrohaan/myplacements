"""Running the weekly TechRadar scan and reading what it found.

The AI half is ``ai_service.discover_tech_developments`` (one company per
call); this module decides **which** companies, keeps the run log and stores
the results. It is built like the opportunity scan (``services.job_scan``):

* **Off until switched on.** The scheduler does nothing while
  ``PlatformSetting.tech_radar_schedule_enabled`` is off, which is how it ships.
* **A lock, not a receipt.** The week's run row is committed before any
  searching, so an hourly cron that fires mid-scan finds it and does nothing.
* **A budget.** At most ``COMPANIES_PER_SCAN`` companies a week, each searched
  with capped tool use, and no company more often than every
  ``REFRESH_DAYS``. The companies with the most pull - on more colleges' books,
  with live roles, drives, and students aiming at them - go first; the rest
  rotate through, least recently read first.
* **Only companies the colleges actually have**, matched across colleges by
  normalised name, so a company that three colleges work with is read once.
"""

import logging
from datetime import date, datetime, timedelta
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.timeutil import local_today
from app.models.college import College
from app.models.company import Company, CompanyRole
from app.models.drive import Drive, DriveParticipant
from app.models.student import Student
from app.models.tech_radar import TechDevelopment, TechRadarCompany, TechRadarScan
from app.services import ai_service
from app.services.ai_service import ScanUnavailable
from app.services.job_scan import _norm

logger = logging.getLogger(__name__)

COMPANIES_PER_SCAN = 12
REFRESH_DAYS = 28
#: How far back the first read of a company looks.
FIRST_LOOKBACK_DAYS = 180
RETENTION_DAYS = 365
STALE_SCAN_MINUTES = 180
#: How long a new item counts as news on a student's Today card.
NEWS_DAYS = 21
#: The weekday the scheduler runs on (0 = Monday), from SCAN_HOUR local.
SCAN_WEEKDAY = 0
SCAN_HOUR = 6


#: Legal suffixes that don't change who the employer is.
_SUFFIXES = {"ltd", "limited", "pvt", "private", "inc", "llp", "plc", "co", "corp", "corporation", "india"}
#: Short names colleges commonly use for the same employer. Folded into one
#: key so the radar reads (and pays for) each employer once.
_ALIASES = {
    "tcs": "tata consultancy services",
    "hcl": "hcltech", "hcl technologies": "hcltech",
    "ltts": "l t technology services", "lti": "ltimindtree", "lti mindtree": "ltimindtree",
    "ibm india": "ibm", "mu sigma": "musigma",
}

#: Errors that will fail every company the same way, so the run stops at the
#: first rather than paying a round trip for each of the rest.
_FATAL = ("api key", "credit balance", "authentication", "permission", "billing")


def company_key(name: Optional[str]) -> str:
    words = _norm(name).split()
    while len(words) > 1 and words[-1] in _SUFFIXES:
        words.pop()
    key = " ".join(words)
    return _ALIASES.get(key, key)[:200]


def clean_url(url: str) -> str:
    """The link without tracking parameters (utm_*, Medium's ?gi=), so one post
    reached two ways is stored once."""
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not (k.lower().startswith("utm_") or k.lower() in {"gi", "ref", "source", "fbclid", "gclid"})]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


def week_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


# --- Which companies ---------------------------------------------------------------


def followed(db: Session, now: Optional[datetime] = None) -> list[dict]:
    """Every employer on an active college's books, merged by name, with how
    much pull it has and the official sources any college recorded for it."""
    now = now or datetime.utcnow()
    rows = (db.query(Company)
            .join(College, College.id == Company.college_id)
            .filter(College.is_active.is_(True),
                    Company.review_status.is_(None) | (Company.review_status == "approved"))
            .all())
    by_key: dict[str, dict] = {}
    for c in rows:
        key = company_key(c.name)
        if not key:
            continue
        e = by_key.setdefault(key, {"key": key, "name": c.name, "company_ids": [], "colleges": set(),
                                    "blog_url": None, "careers_url": None, "website": None, "tech_stack": None})
        e["company_ids"].append(c.id)
        e["colleges"].add(c.college_id)
        for field in ("blog_url", "careers_url", "website", "tech_stack"):
            value = getattr(c, "engineering_blog_url" if field == "blog_url" else field, None)
            if value and not e[field]:
                e[field] = value.strip()

    ids = [i for e in by_key.values() for i in e["company_ids"]]
    roles = dict(db.query(CompanyRole.company_id, func.count(CompanyRole.id))
                 .filter(CompanyRole.company_id.in_(ids or [-1]), CompanyRole.status.in_(("open", "on_hold")))
                 .group_by(CompanyRole.company_id).all())
    drives = dict(db.query(Drive.company_id, func.count(Drive.id))
                  .filter(Drive.company_id.in_(ids or [-1]),
                          (Drive.drive_date.is_(None)) | (Drive.drive_date >= now - timedelta(days=180)))
                  .group_by(Drive.company_id).all())
    targeting = _targeting_counts(db)
    for e in by_key.values():
        e["pull"] = (3 * len(e["colleges"]) + sum(roles.get(i, 0) for i in e["company_ids"])
                     + 2 * sum(drives.get(i, 0) for i in e["company_ids"])
                     + sum(targeting.get(i, 0) for i in e["company_ids"]))
        e["colleges"] = len(e["colleges"])
    return sorted(by_key.values(), key=lambda e: (-e["pull"], e["key"]))


def _targeting_counts(db: Session) -> dict[int, int]:
    """company id -> students who set it as a career target."""
    out: dict[int, int] = {}
    for (targets,) in db.query(Student.career_targets).filter(Student.career_targets.isnot(None)):
        for t in targets or []:
            cid = t.get("company_id") if isinstance(t, dict) else None
            if isinstance(cid, int):
                out[cid] = out.get(cid, 0) + 1
    return out


def pick(db: Session, limit: int = COMPANIES_PER_SCAN, now: Optional[datetime] = None) -> list[dict]:
    """This week's companies: not read in ``REFRESH_DAYS``, most pull first,
    then the longest unread."""
    now = now or datetime.utcnow()
    known = {r.company_key: r for r in db.query(TechRadarCompany)}
    due = []
    for e in followed(db, now):
        row = known.get(e["key"])
        last = row.last_scanned_at if row else None
        if last and last > now - timedelta(days=REFRESH_DAYS):
            continue
        due.append((e, last))
    due.sort(key=lambda t: (t[1] is not None, -t[0]["pull"], t[1] or datetime.min))
    return [e for e, _ in due[:limit]]


# --- Runs --------------------------------------------------------------------------


def claim_scan(db: Session, *, week: Optional[date] = None, triggered_by_id: Optional[int] = None
               ) -> Optional[TechRadarScan]:
    """Take this week's scheduled run, or return None if it is taken. An
    on-demand run (``triggered_by_id`` set) is never blocked by the week."""
    week = week or week_of(local_today())
    if triggered_by_id is None and db.query(TechRadarScan).filter(
            TechRadarScan.week == week, TechRadarScan.triggered_by_id.is_(None)).first():
        return None
    scan = TechRadarScan(week=week, started_at=datetime.utcnow(), status="ok", triggered_by_id=triggered_by_id)
    try:
        db.add(scan)
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    db.refresh(scan)
    return scan


def running(db: Session) -> Optional[TechRadarScan]:
    cutoff = datetime.utcnow() - timedelta(minutes=STALE_SCAN_MINUTES)
    return (db.query(TechRadarScan)
            .filter(TechRadarScan.finished_at.is_(None), TechRadarScan.started_at >= cutoff)
            .order_by(TechRadarScan.started_at.desc()).first())


def stale_scans(db: Session, week: date) -> list[TechRadarScan]:
    cutoff = datetime.utcnow() - timedelta(minutes=STALE_SCAN_MINUTES)
    return (db.query(TechRadarScan)
            .filter(TechRadarScan.week == week, TechRadarScan.triggered_by_id.is_(None),
                    TechRadarScan.finished_at.is_(None), TechRadarScan.started_at < cutoff).all())


def store(db: Session, scan: Optional[TechRadarScan], company: dict, items: list[dict]) -> int:
    """Keep the items not already on file for this company. Returns how many."""
    stored = 0
    for item in items:
        item = {**item, "source_url": clean_url(item["source_url"])}
        dedupe = f"{company['key']}|{item['source_url'].lower()}"[:800]
        if db.query(TechDevelopment.id).filter(TechDevelopment.dedupe_key == dedupe).first():
            continue
        try:
            with db.begin_nested():
                db.add(TechDevelopment(company_key=company["key"], company_name=company["name"],
                                       dedupe_key=dedupe, scan_id=scan.id if scan else None,
                                       retrieved_at=datetime.utcnow(), **item))
            stored += 1
        except IntegrityError:
            logger.info("Skipped a development a concurrent scan had already stored")
    return stored


def _follow_row(db: Session, company: dict) -> TechRadarCompany:
    row = db.query(TechRadarCompany).filter(TechRadarCompany.company_key == company["key"]).first()
    if row is None:
        row = TechRadarCompany(company_key=company["key"], company_name=company["name"])
        db.add(row)
        db.flush()
    return row


def scan_company(db: Session, scan: Optional[TechRadarScan], company: dict, today: Optional[date] = None
                 ) -> tuple[int, int]:
    """Read one company. Returns (found, new). Raises ScanUnavailable."""
    today = today or local_today()
    row = _follow_row(db, company)
    since = (row.last_scanned_at.date() - timedelta(days=7) if row.last_scanned_at
             else today - timedelta(days=FIRST_LOOKBACK_DAYS))
    known = [u for (u,) in db.query(TechDevelopment.source_url)
             .filter(TechDevelopment.company_key == company["key"])
             .order_by(TechDevelopment.retrieved_at.desc()).limit(30)]
    items, _meta = ai_service.discover_tech_developments(
        company=company["name"], blog_url=company.get("blog_url"), careers_url=company.get("careers_url"),
        website=company.get("website"), tech_stack=company.get("tech_stack"),
        since=since, today=today, known_urls=known)
    new = store(db, scan, company, items)
    row.last_scanned_at = datetime.utcnow()
    row.last_error = None
    db.commit()
    return len(items), new


def execute_scan(db: Session, scan: TechRadarScan, limit: int = COMPANIES_PER_SCAN) -> TechRadarScan:
    """Read this week's companies and record the outcome on the run. One
    company failing does not stop the rest; with no API key at all, the run
    fails at the first and says why."""
    companies = pick(db, limit)
    found = new = done = 0
    errors = []
    for company in companies:
        try:
            f, n = scan_company(db, scan, company)
            found, new, done = found + f, new + n, done + 1
        except ScanUnavailable as exc:
            db.rollback()
            errors.append(f"{company['name']}: {exc}")
            row = _follow_row(db, company)
            row.last_error = str(exc)[:500]
            db.commit()
            if any(f in str(exc).lower() for f in _FATAL):
                break
    scan.companies = done
    scan.found = found
    scan.new_count = new
    if companies and not done:
        scan.status = "failed"
    scan.error = "; ".join(errors)[:1000] or None
    scan.finished_at = datetime.utcnow()
    db.commit()
    db.refresh(scan)
    logger.info("TechRadar scan %s: %d companies, %d found, %d new", scan.id, done, found, new)
    return scan


def execute_claimed_scan(scan_id: int) -> None:
    """Background entry point: own session, never raises."""
    db = SessionLocal()
    try:
        scan = db.get(TechRadarScan, scan_id)
        if scan is not None:
            execute_scan(db, scan)
    except Exception:  # noqa: BLE001 - a background task must not die silently
        logger.exception("TechRadar scan %s failed unexpectedly", scan_id)
        try:
            scan = db.get(TechRadarScan, scan_id)
            if scan and scan.finished_at is None:
                scan.status, scan.error, scan.finished_at = "failed", "The scan stopped unexpectedly", datetime.utcnow()
                db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("Could not mark TechRadar scan %s as failed", scan_id)
    finally:
        db.close()


def prune(db: Session, days: int = RETENTION_DAYS) -> int:
    removed = (db.query(TechDevelopment)
               .filter(TechDevelopment.retrieved_at < datetime.utcnow() - timedelta(days=days))
               .delete(synchronize_session=False))
    db.commit()
    return removed


# --- Reading -----------------------------------------------------------------------


def to_dict(d: TechDevelopment) -> dict:
    return {
        "id": d.id, "company": d.company_name, "title": d.title, "summary": d.summary,
        "source_url": d.source_url, "source_name": d.source_name, "source_type": d.source_type,
        "published_on": d.published_on.isoformat() if d.published_on else None,
        "retrieved_at": d.retrieved_at.isoformat(), "concepts": d.concepts or [], "skills": d.skills or [],
        "maturity": d.maturity, "suggested_project": d.suggested_project, "hidden": bool(d.hidden),
    }


def for_company(db: Session, name: str, *, limit: int = 8, include_hidden: bool = False) -> list[dict]:
    q = db.query(TechDevelopment).filter(TechDevelopment.company_key == company_key(name))
    if not include_hidden:
        q = q.filter(TechDevelopment.hidden.is_(False))
    rows = q.order_by(TechDevelopment.published_on.desc().nullslast(), TechDevelopment.retrieved_at.desc()) \
        .limit(limit).all()
    return [to_dict(d) for d in rows]


def last_read(db: Session, name: str) -> Optional[str]:
    row = db.query(TechRadarCompany).filter(TechRadarCompany.company_key == company_key(name)).first()
    return row.last_scanned_at.isoformat() if row and row.last_scanned_at else None


def student_companies(db: Session, student: Student) -> dict[str, str]:
    """company key -> name, for the companies a student is aiming at: their
    career targets, and drives they've applied to that are still ahead."""
    out: dict[str, str] = {}
    ids = []
    for t in student.career_targets or []:
        if not isinstance(t, dict):
            continue
        if isinstance(t.get("company_id"), int):
            ids.append(t["company_id"])
        elif t.get("company"):
            out[company_key(t["company"])] = t["company"]
    ids += [cid for (cid,) in db.query(Drive.company_id)
            .join(DriveParticipant, DriveParticipant.drive_id == Drive.id)
            .filter(DriveParticipant.student_id == student.id,
                    (Drive.drive_date.is_(None)) | (Drive.drive_date >= datetime.utcnow() - timedelta(days=1)))]
    if ids:
        for c in db.query(Company).filter(Company.id.in_(ids), Company.college_id == student.college_id):
            out[company_key(c.name)] = c.name
    return {k: v for k, v in out.items() if k}


def news_for(db: Session, student: Student, today: Optional[date] = None, limit: int = 3) -> list[dict]:
    """New items, from the last ``NEWS_DAYS``, at companies the student is
    aiming at - the Today card's nudge."""
    keys = student_companies(db, student)
    if not keys:
        return []
    since = datetime.utcnow() - timedelta(days=NEWS_DAYS)
    rows = (db.query(TechDevelopment)
            .filter(TechDevelopment.company_key.in_(list(keys)), TechDevelopment.hidden.is_(False),
                    TechDevelopment.retrieved_at >= since)
            .order_by(TechDevelopment.retrieved_at.desc()).limit(limit).all())
    return [to_dict(d) for d in rows]


FEED_DAYS = 180
FEED_PAGE = 20
SCOPES = ("targets", "college", "all")


def college_companies(db: Session, student: Student) -> dict[str, str]:
    """company key -> name for the employers on the student's college's books."""
    if student.college_id is None:
        return {}
    rows = db.query(Company.name).filter(
        Company.college_id == student.college_id,
        Company.review_status.is_(None) | (Company.review_status == "approved"))
    return {company_key(n): n for (n,) in rows if company_key(n)}


def feed(db: Session, student: Student, *, scope: Optional[str] = None, company: Optional[str] = None,
         skill: Optional[str] = None, page: int = 0) -> dict:
    """The student's news page: what employers published about their own
    technology in the last ``FEED_DAYS``, newest first. ``scope`` narrows it to
    the companies they're aiming at or their college works with; with none
    given it picks the narrowest that has anything."""
    from app.models.student_skill import StudentSkill

    targets, college = student_companies(db, student), college_companies(db, student)
    since = datetime.utcnow() - timedelta(days=FEED_DAYS)
    base = db.query(TechDevelopment).filter(TechDevelopment.hidden.is_(False), TechDevelopment.retrieved_at >= since)

    def keys_for(s):
        return list(targets) if s == "targets" else list(college) if s == "college" else None

    def scoped(s):
        keys = keys_for(s)
        return base if keys is None else base.filter(TechDevelopment.company_key.in_(keys or ["-"]))

    counts = {s: scoped(s).count() for s in SCOPES}
    if scope not in SCOPES:
        scope = next((s for s in SCOPES if counts[s]), "all")
    q = scoped(scope)
    if company:
        q = q.filter(TechDevelopment.company_key == company_key(company))
    rows = q.order_by(TechDevelopment.published_on.desc().nullslast(), TechDevelopment.retrieved_at.desc()).all()
    mine = {k.lower() for (k,) in db.query(StudentSkill.skill).filter(StudentSkill.student_id == student.id)}

    facets_companies: dict[str, int] = {}
    facets_skills: dict[str, int] = {}
    for d in rows:
        facets_companies[d.company_name] = facets_companies.get(d.company_name, 0) + 1
        for sk in d.skills or []:
            facets_skills[sk] = facets_skills.get(sk, 0) + 1
    if skill:
        rows = [d for d in rows if skill.lower() in {x.lower() for x in d.skills or []}]
    total = len(rows)
    page = max(0, page)
    items = []
    for d in rows[page * FEED_PAGE:(page + 1) * FEED_PAGE]:
        item = to_dict(d)
        item["you_know"] = [x for x in item["skills"] if x.lower() in mine]
        item["to_learn"] = [x for x in item["skills"] if x.lower() not in mine]
        item["yours"] = d.company_key in targets
        items.append(item)
    top = lambda m, n: [{"name": k, "count": v} for k, v in sorted(m.items(), key=lambda kv: (-kv[1], kv[0]))[:n]]
    return {"scope": scope, "counts": counts, "has_targets": bool(targets), "has_college": bool(college),
            "items": items, "total": total, "page": page, "page_size": FEED_PAGE,
            "companies": top(facets_companies, 30), "skills": top(facets_skills, 20)}

