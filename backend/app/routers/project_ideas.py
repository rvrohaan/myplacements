"""AI project ideas on the portal (``services.project_ideas``). Premium and
Gold; the student's own ideas only."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student
from app.models.project_idea import ProjectIdea
from app.models.student import Student
from app.services import project_ideas
from app.services.coach_ai import CoachUnavailable

portal_router = APIRouter(prefix="/portal/projects", tags=["projects"])


@portal_router.get("")
def list_ideas(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return project_ideas.listing(db, student)


class GenerateIn(BaseModel):
    kind: Literal["industry", "research"]
    focus: Optional[str] = Field(default=None, max_length=300)


@portal_router.post("/generate", status_code=201)
def generate(payload: GenerateIn, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    """Three new ideas. Spends one of the month's suggestions for that kind
    (Free 0); a failed AI call spends none."""
    try:
        rows = project_ideas.generate(db, student, payload.kind, (payload.focus or "").strip() or None)
    except CoachUnavailable as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc))
    return {"new": [r.id for r in rows], **project_ideas.listing(db, student)}


def _own(db: Session, student: Student, idea_id: int) -> ProjectIdea:
    r = db.get(ProjectIdea, idea_id)
    if r is None or r.student_id != student.id:
        raise HTTPException(status_code=404, detail="Not found")
    return r


class StatusIn(BaseModel):
    status: Literal["idea", "saved", "started", "done"]


@portal_router.put("/{idea_id}")
def set_status(idea_id: int, payload: StatusIn, student: Student = Depends(get_current_student),
               db: Session = Depends(get_db)):
    r = _own(db, student, idea_id)
    r.status = payload.status
    db.commit()
    return project_ideas.to_dict(r)


@portal_router.delete("/{idea_id}", status_code=204)
def delete(idea_id: int, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    db.delete(_own(db, student, idea_id))
    db.commit()
