"""Mentoring: who to suggest to a student, who has room, and what each side sees.

Matching is plain rules with stated reasons, like the rest of the coach. The
reason a mentor is suggested is the most useful thing on the card ("works at
Zoho, where you have a drive on the 17th"), so it is computed, not implied.

What each side is shown is deliberate:

* a student sees a mentor's professional profile - never their email or phone.
  Contact happens through the session (a meeting link the mentor provides);
* a mentor sees a requesting student's name, branch, batch, target roles and,
  if the student has chosen to share one, their placement passport link - never
  CGPA, backlogs or the risk band, which are the college's business.
"""

from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.drive import Drive, DriveParticipant, DriveStatus
from app.models.mentoring import (
    ACTIVE, COMPLETED, OPEN_SESSION_STATUSES, SCHEDULED, Mentor, MentorSession,
)
from app.models.student import Student
from app.services.readiness import ROLE_CATALOGUE, catalogue_role, targets_of

#: Q&A groups: one per catalogue role, plus two that are not roles.
GROUPS = list(ROLE_CATALOGUE) + ["Higher Studies", "General"]


def _norm(text: Optional[str]) -> str:
    return " ".join((text or "").lower().split())


def load(db: Session, mentor: Mentor) -> int:
    """Sessions currently on a mentor's plate: requests waiting on them, and
    scheduled sessions that have not happened yet."""
    now = datetime.utcnow()
    return (
        db.query(func.count(MentorSession.id))
        .filter(
            MentorSession.mentor_id == mentor.id,
            MentorSession.status.in_(OPEN_SESSION_STATUSES),
            (MentorSession.scheduled_at.is_(None)) | (MentorSession.scheduled_at >= now - timedelta(hours=1)),
        )
        .scalar()
        or 0
    )


def ratings(db: Session, mentor_ids: list[int]) -> dict[int, dict]:
    if not mentor_ids:
        return {}
    rows = (
        db.query(MentorSession.mentor_id, func.count(MentorSession.id), func.avg(MentorSession.rating))
        .filter(MentorSession.mentor_id.in_(mentor_ids), MentorSession.status == COMPLETED)
        .group_by(MentorSession.mentor_id)
        .all()
    )
    rated = dict(
        db.query(MentorSession.mentor_id, func.count(MentorSession.rating))
        .filter(MentorSession.mentor_id.in_(mentor_ids), MentorSession.rating.isnot(None))
        .group_by(MentorSession.mentor_id)
        .all()
    )
    return {
        mid: {"sessions": n, "rating": round(float(avg), 1) if avg is not None else None, "ratings": rated.get(mid, 0)}
        for mid, n, avg in rows
    }


def public_profile(mentor: Mentor, *, stats: Optional[dict] = None, full: Optional[bool] = None) -> dict:
    """What a student may see. No email, no phone."""
    return {
        "id": mentor.id,
        "name": mentor.full_name,
        "kind": mentor.kind,
        "company": mentor.company,
        "designation": mentor.designation,
        "graduation_year": mentor.graduation_year,
        "branch": mentor.branch,
        "expertise": [e.strip() for e in (mentor.expertise or "").split(",") if e.strip()],
        "groups": mentor.groups or [],
        "bio": mentor.bio,
        "linkedin_url": mentor.linkedin_url,
        "availability": mentor.availability,
        "sessions": (stats or {}).get("sessions", 0),
        "rating": (stats or {}).get("rating"),
        "full": full,
    }


def student_context(db: Session, student: Student) -> dict:
    """What matching reads about a student: their target roles, and the
    companies they have a live interest in (applied, or an upcoming drive they
    are eligible for)."""
    from app.routers.portal import _is_eligible

    applied = (
        db.query(Drive)
        .join(DriveParticipant, DriveParticipant.drive_id == Drive.id)
        .filter(DriveParticipant.student_id == student.id)
        .all()
    )
    upcoming = (
        db.query(Drive)
        .join(Company, Drive.company_id == Company.id)
        .filter(Company.college_id == student.college_id, Drive.status == DriveStatus.UPCOMING)
        .all()
    )
    companies: dict[str, str] = {}
    for d in applied + [d for d in upcoming if _is_eligible(d, student)]:
        if d.company_name:
            companies.setdefault(_norm(d.company_name), d.company_name)
    targets = [t["role"] for t in targets_of(student)]
    return {
        "targets": targets,
        "target_catalogue": {catalogue_role(t) or t for t in targets},
        "companies": companies,
        "branch": _norm(student.branch),
    }


def match(mentor: Mentor, ctx: dict) -> tuple[float, list[str]]:
    score, reasons = 0.0, []
    company = _norm(mentor.company)
    if company:
        hit = next((name for key, name in ctx["companies"].items() if key == company or key in company or company in key), None)
        if hit:
            score += 3
            reasons.append(f"Works at {mentor.company}, where you have a drive")
    groups = set(mentor.groups or [])
    role_hit = next((t for t in ctx["target_catalogue"] if t in groups), None)
    if not role_hit and mentor.designation:
        guessed = catalogue_role(mentor.designation)
        role_hit = guessed if guessed in ctx["target_catalogue"] else None
    if role_hit:
        score += 2
        reasons.append(f"Mentors for {role_hit}, your target role")
    if mentor.branch and _norm(mentor.branch) == ctx["branch"]:
        score += 1
        reasons.append(f"Also from {mentor.branch}")
    if mentor.kind == "senior":
        score += 0.5
        reasons.append("Recently placed senior from your college")
    return score, reasons


def directory(db: Session, student: Student) -> list[dict]:
    mentors = (
        db.query(Mentor)
        .filter(Mentor.college_id == student.college_id, Mentor.status == ACTIVE)
        .all()
    )
    # A student never sees themselves in the directory (a placed senior who mentors).
    mentors = [m for m in mentors if m.user_id != student.user_id]
    stats = ratings(db, [m.id for m in mentors])
    ctx = student_context(db, student)
    out = []
    for m in mentors:
        score, reasons = match(m, ctx)
        full = load(db, m) >= (m.weekly_capacity or 0)
        out.append({**public_profile(m, stats=stats.get(m.id), full=full), "match": score, "reasons": reasons})
    out.sort(key=lambda x: (-x["match"], x["full"], -(x["rating"] or 0), x["name"] or ""))
    return out


def student_card(student: Student) -> dict:
    """What a mentor sees about a student who wrote to them."""
    return {
        "id": student.id,
        "name": student.full_name,
        "branch": student.branch,
        "batch_year": student.batch_year,
        "targets": [t["role"] for t in targets_of(student)],
        "passport_path": f"/p/{student.passport_token}" if student.passport_token else None,
    }


def session_out(s: MentorSession, *, for_mentor: bool) -> dict:
    out = {
        "id": s.id,
        "topic": s.topic,
        "message": s.message,
        "preferred_times": s.preferred_times,
        "status": s.status,
        "scheduled_at": s.scheduled_at,
        "duration_minutes": s.duration_minutes,
        "meeting_link": s.meeting_link if s.status in (SCHEDULED, COMPLETED) else None,
        "mentor_note": s.mentor_note,
        "rating": s.rating,
        "feedback": s.feedback,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
    }
    if for_mentor:
        out["student"] = student_card(s.student) if s.student else None
    else:
        out["mentor"] = public_profile(s.mentor) if s.mentor else None
    return out
