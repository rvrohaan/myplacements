"""Reading and writing a student's achievements, and who has checked them.

The one place that writes ``achievements`` rows and the **only** place that
assigns ``Student.projects``, ``Student.internships`` and
``Student.certifications`` (see ``models.achievement``). The shape copies
``services.skills``: rows are the truth, the free-text columns are a cache
rebuilt by :func:`resync`, and an officer editing the free text replaces only
what the office itself asserted.

Verification is the point. A row moves unreviewed -> pending when the student
asks for it to be checked, and pending -> verified / rejected when a member of
staff does. Editing a reviewed row sends it back to unreviewed: a verification
is of what was checked, not of whatever the row says later.
"""

import re
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.achievement import (
    CERTIFICATION,
    IMPORT,
    INTERNSHIP,
    OFFICER,
    PENDING,
    PROJECT,
    REJECTED,
    STUDENT,
    UNREVIEWED,
    VERIFIED,
    Achievement,
)
from app.models.student import Student
from app.models.user import User

#: The free-text column each kind is cached into. Competitions and publications
#: have no column of their own and read as projects to everything downstream.
_CACHE_COLUMN = {
    PROJECT: "projects",
    INTERNSHIP: "internships",
    CERTIFICATION: "certifications",
}

#: The fields whose change voids a review. Dates and the description are part of
#: the claim a reviewer checked, so they count.
CLAIM_FIELDS = ("kind", "title", "organisation", "description", "skills", "url",
                "start_date", "end_date")


def split_items(text: Optional[str], *, commas: bool = True) -> list[str]:
    """Free text as one item per line (or ';' / '|').

    A single line is split on commas only when every piece is short, like a list
    of names ("Library app, Weather dashboard"). "Summer intern, web team at a
    startup" is one internship described with a comma. Internships pass
    ``commas=False`` altogether: they are written role-comma-place ("Research
    intern, department lab"), where both halves are short and the heuristic
    would turn one internship into two.
    """
    if not text or not text.strip():
        return []
    parts = [p.strip(" -•\t") for p in re.split(r"[\n;|]+", text) if p.strip(" -•\t")]
    if commas and len(parts) == 1:
        pieces = [p.strip() for p in text.split(",") if p.strip()]
        if len(pieces) > 1 and all(len(p.split()) <= 4 for p in pieces):
            return pieces
    return parts


def _norm(text: str) -> str:
    return " ".join(text.strip().lower().split())


def line_of(row: Achievement) -> str:
    """How a row reads in the free-text cache - and so how it is matched when an
    officer edits that text and sends it back."""
    return f"{row.title} ({row.organisation})" if row.organisation else row.title


def rows_for(db: Session, student_id: int) -> list[Achievement]:
    return (
        db.query(Achievement)
        .filter(Achievement.student_id == student_id)
        .order_by(Achievement.created_at.desc(), Achievement.id.desc())
        .all()
    )


def rows_for_many(db: Session, student_ids: list[int]) -> dict[int, list[Achievement]]:
    out: dict[int, list[Achievement]] = {sid: [] for sid in student_ids}
    if student_ids:
        for r in db.query(Achievement).filter(Achievement.student_id.in_(student_ids)):
            out[r.student_id].append(r)
    return out


def _seed_from_free_text(db: Session, student: Student) -> None:
    """Lift what the free-text columns held into rows, once.

    Runs before any write, so nothing a student or officer already typed is lost
    the first time either of them touches the new rows. A no-op as soon as the
    student has any row at all.
    """
    if db.query(Achievement.id).filter(Achievement.student_id == student.id).first():
        return
    for kind, column in _CACHE_COLUMN.items():
        for item in split_items(getattr(student, column), commas=kind != INTERNSHIP)[:30]:
            db.add(Achievement(
                student_id=student.id, college_id=student.college_id, kind=kind,
                title=item[:200], source=IMPORT, status=UNREVIEWED,
            ))
    db.flush()


def resync(db: Session, student: Student) -> None:
    """Rewrite the three free-text columns from the rows. Their only writer.

    Verified items lead, so the text a human or an AI prompt skims starts with
    what was actually checked. Rejected items are left out.
    """
    db.flush()
    lines: dict[str, list[str]] = {c: [] for c in _CACHE_COLUMN.values()}
    rows = sorted(rows_for(db, student.id), key=lambda r: (r.status != VERIFIED, r.id))
    for r in rows:
        if r.status == REJECTED:
            continue
        column = _CACHE_COLUMN.get(r.kind, "projects")
        lines[column].append(line_of(r))
    for column, items in lines.items():
        setattr(student, column, "\n".join(items) if items else None)


def record_text(db: Session, student: Student, kind: str, text: Optional[str]) -> None:
    """An officer editing one of the free-text fields on the staff form.

    Lines already on the profile are left as they are, whoever added them and
    however far they got through review. A new line becomes an office-entered
    row. A line the officer removed disappears only if the office put it there,
    or it came over from the old free text and nobody has asked for it to be
    checked since: a student's own entry is not the office's to delete, the same
    rule ``skills.record`` applies.
    """
    _seed_from_free_text(db, student)
    wanted: dict[str, str] = {}
    for item in split_items(text, commas=kind != INTERNSHIP):
        wanted.setdefault(_norm(item), item)

    rows = [r for r in rows_for(db, student.id)
            if _CACHE_COLUMN.get(r.kind, "projects") == _CACHE_COLUMN[kind]]
    present = {_norm(line_of(r)) for r in rows}
    for key, item in wanted.items():
        if key not in present:
            db.add(Achievement(
                student_id=student.id, college_id=student.college_id, kind=kind,
                title=item[:200], source=OFFICER, status=UNREVIEWED,
            ))
    for r in rows:
        removable = r.source == OFFICER or (r.source == IMPORT and r.status == UNREVIEWED)
        if removable and _norm(line_of(r)) not in wanted:
            db.delete(r)
    resync(db, student)


def create(db: Session, student: Student, data: dict, *, submit: bool) -> Achievement:
    _seed_from_free_text(db, student)
    row = Achievement(student_id=student.id, college_id=student.college_id,
                      source=STUDENT, status=UNREVIEWED, **data)
    db.add(row)
    if submit:
        _submit(row)
    resync(db, student)
    return row


def student_can_edit(row: Achievement) -> bool:
    """A student owns what they added and what came over from the old free text.
    An office entry is the college's record, like an officer-entered skill."""
    return row.source in (STUDENT, IMPORT)


def update(db: Session, student: Student, row: Achievement, data: dict) -> Achievement:
    changed = any(k in CLAIM_FIELDS and getattr(row, k) != v for k, v in data.items())
    for k, v in data.items():
        setattr(row, k, v)
    if changed and row.status in (VERIFIED, REJECTED):
        _clear_review(row)
        row.status = UNREVIEWED
    resync(db, student)
    return row


def delete(db: Session, student: Student, row: Achievement) -> None:
    db.delete(row)
    resync(db, student)


def _clear_review(row: Achievement) -> None:
    row.reviewed_by_id = None
    row.reviewed_at = None
    row.review_note = None


def _submit(row: Achievement) -> None:
    row.status = PENDING
    row.submitted_at = datetime.utcnow()
    _clear_review(row)


def submit(db: Session, student: Student, row: Achievement) -> Achievement:
    """Ask staff to check it. Allowed again after a rejection, once fixed."""
    if row.status not in (UNREVIEWED, REJECTED):
        raise ValueError("Only an unreviewed or rejected item can be sent for verification.")
    _submit(row)
    resync(db, student)
    return row


def review(db: Session, row: Achievement, *, actor: User, approve: bool,
           note: Optional[str]) -> Achievement:
    """A member of staff checking an item. A rejection must say why - the student
    is the one who has to act on it."""
    note = (note or "").strip() or None
    if not approve and not note:
        raise ValueError("Say why it is being rejected, so the student can fix it.")
    row.status = VERIFIED if approve else REJECTED
    row.reviewed_by_id = actor.id
    row.reviewed_at = datetime.utcnow()
    row.review_note = note
    student = db.get(Student, row.student_id)
    if student:
        resync(db, student)
    return row


#: How much an item is worth to readiness, by what backs it. The same ladder as
#: readiness.SKILL_TRUST (trained 1.0, officer 0.85, student 0.7): checked by
#: staff counts in full, an unchecked office entry nearly so, the student's own
#: word - including anything still pending - at 0.7. Free text that has not been
#: lifted into rows yet is the student's word too, so it is weighted the same
#: (TEXT_TRUST), and moving onto rows never costs a student points.
VERIFIED_TRUST = 1.0
OFFICE_TRUST = 0.85
TEXT_TRUST = 0.7


def trust_of(row: Achievement) -> float:
    if row.status == VERIFIED:
        return VERIFIED_TRUST
    return OFFICE_TRUST if row.source == OFFICER else TEXT_TRUST


def counts(rows: list[Achievement]) -> dict:
    """What readiness and the recruiter view read. Plain counts are what is on
    the profile; ``weighted_*`` is the trust-weighted sum the score uses; the
    best certification's trust decides how much the certifications earn.
    Rejected rows count for nothing. Competitions and publications are projects.
    """
    out = {"projects": 0, "internships": 0, "verified_projects": 0, "verified_internships": 0,
           "weighted_projects": 0.0, "weighted_internships": 0.0,
           "certifications": 0, "verified_certifications": 0, "certification_trust": 0.0}
    for r in rows:
        if r.status == REJECTED:
            continue
        t = trust_of(r)
        if r.kind == CERTIFICATION:
            out["certifications"] += 1
            out["verified_certifications"] += r.status == VERIFIED
            out["certification_trust"] = max(out["certification_trust"], t)
            continue
        key = "internships" if r.kind == INTERNSHIP else "projects"
        out[key] += 1
        out[f"weighted_{key}"] += t
        if r.status == VERIFIED:
            out[f"verified_{key}"] += 1
    return out


def to_dict(row: Achievement) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "title": row.title,
        "organisation": row.organisation,
        "description": row.description,
        "skills": row.skills or [],
        "url": row.url,
        "start_date": row.start_date.isoformat() if isinstance(row.start_date, date) else None,
        "end_date": row.end_date.isoformat() if isinstance(row.end_date, date) else None,
        "source": row.source,
        "status": row.status,
        "submitted_at": row.submitted_at.isoformat() if row.submitted_at else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "reviewer_name": row.reviewer_name,
        "review_note": row.review_note,
        "editable": student_can_edit(row),
    }
