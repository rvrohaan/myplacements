"""Achievements: the student records them, staff verify them.

Two routers. The portal one only ever touches the signed-in student's own rows;
the staff one is tenant-scoped like every staff router and is where a faculty
member or officer works through the verification queue.
"""

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_staff, get_current_student
from app.models.achievement import KINDS, PENDING, STATUSES, Achievement
from app.models.student import Student
from app.models.user import User
from app.services import achievements, notify

portal_router = APIRouter(prefix="/portal/me/achievements", tags=["achievements"])
staff_router = APIRouter(prefix="/achievements", tags=["achievements"],
                         dependencies=[Depends(get_current_staff)])

Kind = Literal["project", "internship", "certification", "competition", "publication"]
assert set(KINDS) == set(Kind.__args__)  # one vocabulary, checked at import


class AchievementIn(BaseModel):
    kind: Kind
    title: str = Field(min_length=2, max_length=200)
    organisation: Optional[str] = Field(default=None, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    skills: list[str] = Field(default_factory=list, max_length=20)
    url: Optional[str] = Field(default=None, max_length=500)
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @field_validator("title", "organisation", "description", "url")
    @classmethod
    def _strip(cls, v):
        if v is None:
            return v
        v = v.strip()
        return v or None

    @field_validator("url")
    @classmethod
    def _link(cls, v):
        # A reviewer is going to open it, so it has to be a web link and not,
        # say, a javascript: URL rendered into the staff app.
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("Link must start with http:// or https://")
        return v

    @field_validator("skills")
    @classmethod
    def _skills(cls, v):
        out: list[str] = []
        for s in v:
            s = " ".join(s.split())[:60]
            if s and s.lower() not in {x.lower() for x in out}:
                out.append(s)
        return out

    def checked(self) -> dict:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise HTTPException(status_code=422, detail="End date is before the start date.")
        return self.model_dump()


class AchievementCreate(AchievementIn):
    #: Send it straight to staff for verification.
    submit: bool = False


def _own(db: Session, student: Student, achievement_id: int) -> Achievement:
    row = db.get(Achievement, achievement_id)
    if not row or row.student_id != student.id:
        raise HTTPException(status_code=404, detail="Not found")
    return row


def _verifiable(student: Student) -> None:
    """Verification is done by a college's staff; with no college there is no
    one to send it to. The item stays on the profile as the student's own."""
    if student.college_id is None:
        raise HTTPException(
            status_code=409,
            detail="Verification is done by a college's placement staff. It stays on your profile as your own entry.",
        )


def _editable(row: Achievement) -> None:
    if not achievements.student_can_edit(row):
        raise HTTPException(
            status_code=403,
            detail="This was added by the placement office. Ask them to change it.",
        )


@portal_router.get("")
def my_achievements(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    # Reading is where the old free text first shows up as rows, so a student
    # opening the page sees what they already had rather than an empty list.
    achievements._seed_from_free_text(db, student)
    db.commit()
    return {"items": [achievements.to_dict(r) for r in achievements.rows_for(db, student.id)]}


@portal_router.post("", status_code=201)
def add_achievement(payload: AchievementCreate, db: Session = Depends(get_db),
                    student: Student = Depends(get_current_student)):
    data = payload.checked()
    submit = data.pop("submit")
    if submit:
        _verifiable(student)
    row = achievements.create(db, student, data, submit=submit)
    if submit:
        notify.achievement_submitted(db, student=student)
    db.commit()
    db.refresh(row)
    return achievements.to_dict(row)


@portal_router.put("/{achievement_id}")
def edit_achievement(achievement_id: int, payload: AchievementIn, db: Session = Depends(get_db),
                     student: Student = Depends(get_current_student)):
    row = _own(db, student, achievement_id)
    _editable(row)
    achievements.update(db, student, row, payload.checked())
    db.commit()
    db.refresh(row)
    return achievements.to_dict(row)


@portal_router.delete("/{achievement_id}", status_code=204)
def remove_achievement(achievement_id: int, db: Session = Depends(get_db),
                       student: Student = Depends(get_current_student)):
    row = _own(db, student, achievement_id)
    _editable(row)
    achievements.delete(db, student, row)
    db.commit()


@portal_router.post("/{achievement_id}/submit")
def submit_achievement(achievement_id: int, db: Session = Depends(get_db),
                       student: Student = Depends(get_current_student)):
    row = _own(db, student, achievement_id)
    _editable(row)
    _verifiable(student)
    try:
        achievements.submit(db, student, row)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    notify.achievement_submitted(db, student=student)
    db.commit()
    db.refresh(row)
    return achievements.to_dict(row)


# ---------------------------------------------------------------------------
# Staff
# ---------------------------------------------------------------------------


def _scoped(db: Session, user: User):
    q = db.query(Achievement, Student).join(Student, Student.id == Achievement.student_id)
    if user.college_id:
        q = q.filter(Student.college_id == user.college_id)
    return q


def _staff_row(a: Achievement, s: Student) -> dict:
    return {**achievements.to_dict(a), "student": {
        "id": s.id, "name": s.full_name, "roll_number": s.roll_number,
        "branch": s.branch, "batch_year": s.batch_year,
    }}


@staff_router.get("")
def review_queue(
    status: str = Query(PENDING),
    branch: Optional[str] = None,
    student_id: Optional[int] = None,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_staff),
):
    if status not in STATUSES and status != "all":
        raise HTTPException(status_code=422, detail="Unknown status")
    q = _scoped(db, user)
    if status != "all":
        q = q.filter(Achievement.status == status)
    if branch:
        q = q.filter(Student.branch == branch)
    if student_id:
        q = q.filter(Student.id == student_id)
    # Oldest request first: whoever has waited longest is seen first.
    q = q.order_by(Achievement.submitted_at.asc().nulls_last(), Achievement.id.asc())
    pending = _scoped(db, user).filter(Achievement.status == PENDING).count()
    return {"items": [_staff_row(a, s) for a, s in q.limit(limit)], "pending": pending}


class ReviewIn(BaseModel):
    decision: Literal["verify", "reject"]
    note: Optional[str] = Field(default=None, max_length=1000)


@staff_router.post("/{achievement_id}/review")
def review_achievement(achievement_id: int, payload: ReviewIn, db: Session = Depends(get_db),
                       user: User = Depends(get_current_staff)):
    found = _scoped(db, user).filter(Achievement.id == achievement_id).first()
    if not found:
        raise HTTPException(status_code=404, detail="Not found")
    row, student = found
    try:
        achievements.review(db, row, actor=user, approve=payload.decision == "verify",
                            note=payload.note)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    db.commit()
    db.refresh(row)
    return _staff_row(row, student)
