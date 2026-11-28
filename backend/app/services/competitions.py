"""Competition discovery (``models.competition``).

* The weekly scan (``claim_scan`` -> ``execute_claimed_scan``) asks the AI for
  open competitions, keeps only those whose registration link it was shown,
  and stores new ones as published. A competition seen again gets its dates
  refreshed but keeps any edit or hide the owner made.
* ``for_student`` is what a student reads: open competitions (deadline today
  or later, or not stated and not yet over), matched to the student's
  discipline and skills, with their own saved / registered / took-part mark.
"""

import logging
import re
from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.timeutil import local_today
from app.models.competition import Competition, CompetitionInterest, CompetitionScan
from app.models.student import Student
from app.services import ai_service, readiness, skills
from app.services.ai_service import ScanUnavailable

logger = logging.getLogger(__name__)

SCAN_WEEKDAY = 2   # Wednesday: Monday belongs to the TechRadar
SCAN_HOUR = 6
STALE_SCAN_MINUTES = 60
#: Finished competitions are kept this long (students' "took part" marks point
#: at them), then pruned.
RETENTION_DAYS = 180

#: Programme / branch words -> discipline tags (``models.competition.DISCIPLINES``).
_DISCIPLINE_WORDS = {
    "engineering": ("b.e", "b.tech", "btech", "m.tech", "mtech", "engineering", "m.e", "mechanical", "mech",
                    "civil", "electrical", "electronics", "ece", "eee", "chemical", "aerospace", "automobile",
                    "instrumentation", "biotechnology", "cse"),
    "computer_science": ("computer", "cse", "information technology", " it", "data science", "artificial",
                         "ai", "software", "bca", "mca", "cyber"),
    "management": ("mba", "bba", "pgdm", "management", "business"),
    "commerce": ("b.com", "bcom", "m.com", "commerce", "accounting", "finance", "ca "),
    "science": ("b.sc", "bsc", "m.sc", "msc", "science", "physics", "chemistry", "mathematics", "biology"),
    "design": ("design", "b.des", "architecture", "b.arch", "fashion"),
    "law": ("llb", "law", "ll.b", "ba llb"),
    "medicine_pharmacy": ("mbbs", "pharm", "nursing", "medical", "bds", "physiotherapy"),
    "arts": ("b.a", "ba ", "m.a", "arts", "humanities", "journalism", "mass comm"),
}


def week_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def dedupe_key(title: str, organiser: Optional[str]) -> str:
    def norm(text: Optional[str]) -> str:
        text = re.sub(r"\b20\d\d\b", " ", (text or "").lower())  # "SIH 2026" and "SIH" are one contest a year apart
        return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())
    return f"{norm(title)}|{norm(organiser)}"[:400]


def disciplines_of(student: Student) -> set[str]:
    """Discipline tags for the student's programme and branch. Whole words, so
    "ai" does not match "chain" and "it" does not match "digital"."""
    text = f"{student.programme or ''} {student.branch or ''}".lower()
    return {tag for tag, words in _DISCIPLINE_WORDS.items()
            if any(re.search(rf"(?<![a-z0-9]){re.escape(w.strip())}(?![a-z0-9])", text) for w in words)}


def is_open(c: Competition, today: date) -> bool:
    if c.registration_deadline is not None:
        return c.registration_deadline >= today
    if c.ends_on is not None:
        return c.ends_on >= today
    return True


def to_dict(c: Competition) -> dict:
    return {
        "id": c.id, "title": c.title, "organiser": c.organiser, "kind": c.kind, "mode": c.mode,
        "location": c.location, "eligibility": c.eligibility, "disciplines": c.disciplines or ["any"],
        "skills": c.skills or [], "summary": c.summary, "prizes": c.prizes, "team_size": c.team_size,
        "fee": c.fee, "registration_url": c.registration_url,
        "registration_deadline": c.registration_deadline.isoformat() if c.registration_deadline else None,
        "starts_on": c.starts_on.isoformat() if c.starts_on else None,
        "ends_on": c.ends_on.isoformat() if c.ends_on else None,
    }


def to_admin(c: Competition) -> dict:
    return {**to_dict(c), "status": c.status, "source": c.source,
            "created_at": c.created_at.isoformat() if c.created_at else None}


# --- For students -------------------------------------------------------------------


def _student_skills(db: Session, student: Student) -> set[str]:
    out = {g["label"].lower() for g in skills.grouped(db, student.id)}
    for t in readiness.targets_of(student):
        out |= {s.lower() for s in t.get("skills") or []}
    return out


def match(c: Competition, disciplines: set[str], known: set[str]) -> tuple[bool, list[str]]:
    """Whether the competition is open to the student's discipline, and which
    of its skills the student already has."""
    tags = set(c.disciplines or ["any"])
    fits = "any" in tags or bool(tags & disciplines) or not disciplines
    have = [s for s in (c.skills or []) if s.lower() in known]
    return fits, have


def for_student(db: Session, student: Student, *, scope: str = "for_you", kind: Optional[str] = None,
                mode: Optional[str] = None, q: Optional[str] = None, today: Optional[date] = None) -> dict:
    today = today or local_today()
    marks = {i.competition_id: i.status for i in
             db.query(CompetitionInterest).filter(CompetitionInterest.student_id == student.id)}
    rows = db.query(Competition).filter(Competition.status == "published").all()
    tags, known = disciplines_of(student), _student_skills(db, student)
    items = []
    for c in rows:
        mine = marks.get(c.id)
        if scope == "mine":
            if not mine:
                continue
        elif not is_open(c, today):
            continue
        if kind and c.kind != kind:
            continue
        if mode and c.mode != mode:
            continue
        if q and q.strip():
            needle = q.strip().lower()
            hay = " ".join(str(x or "") for x in (c.title, c.organiser, c.summary, " ".join(c.skills or []))).lower()
            if needle not in hay:
                continue
        fits, have = match(c, tags, known)
        if scope == "for_you" and not fits:
            continue
        days_left = (c.registration_deadline - today).days if c.registration_deadline else None
        items.append({**to_dict(c), "fits_discipline": fits, "your_skills": have, "days_left": days_left,
                      "mark": mine})
    # For you: skill matches first, then the soonest deadline. Otherwise by deadline.
    items.sort(key=lambda i: (-len(i["your_skills"]) if scope == "for_you" else 0,
                              i["days_left"] if i["days_left"] is not None else 10_000, i["title"].lower()))
    return {"items": items, "disciplines": sorted(tags),
            "counts": {s: sum(1 for v in marks.values() if v == s) for s in ("saved", "registered", "done")}}


def set_mark(db: Session, student: Student, competition: Competition, status: Optional[str]) -> Optional[str]:
    row = (db.query(CompetitionInterest)
           .filter(CompetitionInterest.student_id == student.id, CompetitionInterest.competition_id == competition.id)
           .first())
    if status is None:
        if row:
            db.delete(row)
    elif row:
        row.status = status
    else:
        db.add(CompetitionInterest(student_id=student.id, competition_id=competition.id, status=status))
    db.commit()
    return status


# --- The weekly scan ------------------------------------------------------------------


def claim_scan(db: Session, *, week: Optional[date] = None, triggered_by_id: Optional[int] = None
               ) -> Optional[CompetitionScan]:
    week = week or week_of(local_today())
    if triggered_by_id is None and db.query(CompetitionScan).filter(
            CompetitionScan.week == week, CompetitionScan.triggered_by_id.is_(None)).first():
        return None
    scan = CompetitionScan(week=week, started_at=datetime.utcnow(), status="ok", triggered_by_id=triggered_by_id)
    try:
        db.add(scan)
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    db.refresh(scan)
    return scan


def running(db: Session) -> Optional[CompetitionScan]:
    cutoff = datetime.utcnow() - timedelta(minutes=STALE_SCAN_MINUTES)
    return (db.query(CompetitionScan)
            .filter(CompetitionScan.finished_at.is_(None), CompetitionScan.started_at >= cutoff)
            .order_by(CompetitionScan.started_at.desc()).first())


def stale_scans(db: Session, week: date) -> list[CompetitionScan]:
    cutoff = datetime.utcnow() - timedelta(minutes=STALE_SCAN_MINUTES)
    return (db.query(CompetitionScan)
            .filter(CompetitionScan.week == week, CompetitionScan.triggered_by_id.is_(None),
                    CompetitionScan.finished_at.is_(None), CompetitionScan.started_at < cutoff).all())


def store(db: Session, scan: Optional[CompetitionScan], items: list[dict]) -> int:
    """New competitions in; ones already known get fresher dates only - the
    owner's edits and hides are never undone by a scan."""
    new = 0
    for item in items:
        key = dedupe_key(item["title"], item.get("organiser"))
        row = db.query(Competition).filter(Competition.dedupe_key == key).first()
        if row is None:
            db.add(Competition(dedupe_key=key, source="scan", status="published",
                               scan_id=scan.id if scan else None, **item))
            new += 1
        elif row.source == "scan":
            for field in ("registration_deadline", "starts_on", "ends_on"):
                if item.get(field):
                    setattr(row, field, item[field])
    db.commit()
    return new


def execute_scan(db: Session, scan: CompetitionScan) -> CompetitionScan:
    today = local_today()
    known = [f"{c.title} ({c.organiser})" if c.organiser else c.title
             for c in db.query(Competition).all() if is_open(c, today)]
    try:
        items, meta = ai_service.discover_competitions(today=today, known=known)
        scan.found = len(items)
        scan.new_count = store(db, scan, items)
        logger.info("Competition scan %s: %d found, %d new, %d unseen links dropped",
                    scan.id, scan.found, scan.new_count, meta.get("dropped", 0))
    except ScanUnavailable as exc:
        db.rollback()
        scan.status, scan.error = "failed", str(exc)[:1000]
    scan.finished_at = datetime.utcnow()
    db.commit()
    db.refresh(scan)
    return scan


def execute_claimed_scan(scan_id: int) -> None:
    """Background entry point: own session, never raises."""
    db = SessionLocal()
    try:
        scan = db.get(CompetitionScan, scan_id)
        if scan is not None:
            execute_scan(db, scan)
    except Exception:  # noqa: BLE001 - a background task must not die silently
        logger.exception("Competition scan %s failed unexpectedly", scan_id)
        try:
            scan = db.get(CompetitionScan, scan_id)
            if scan and scan.finished_at is None:
                scan.status, scan.error, scan.finished_at = "failed", "The scan stopped unexpectedly", datetime.utcnow()
                db.commit()
        except Exception:  # noqa: BLE001
            logger.exception("Could not mark competition scan %s as failed", scan_id)
    finally:
        db.close()


def prune(db: Session, today: Optional[date] = None) -> int:
    """Drop competitions that ended (or closed) more than ``RETENTION_DAYS`` ago."""
    cutoff = (today or local_today()) - timedelta(days=RETENTION_DAYS)
    old = [c for c in db.query(Competition).all()
           if (c.ends_on or c.registration_deadline) and (c.ends_on or c.registration_deadline) < cutoff]
    for c in old:
        db.delete(c)
    db.commit()
    return len(old)
