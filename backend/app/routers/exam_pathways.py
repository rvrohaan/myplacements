"""Competitive examination pathways (``services.exam_pathways``).

* Students - with a college or without - read the catalogue at
  ``/portal/exams`` and mark the exams they are preparing for. Free.
* The platform owner curates it from the console at ``/exam-pathways``,
  including this year's cycle, which an AI check can draft from the official
  pages (costs credit; a suggestion for the form, never saved by itself).
"""

import logging
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_student, require_roles
from app.core.timeutil import local_today
from app.models.competition import DISCIPLINES
from app.models.exam_pathway import CATEGORIES, ExamPathway
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import ai_service
from app.services import exam_pathways as exams

logger = logging.getLogger(__name__)

portal_router = APIRouter(prefix="/portal/exams", tags=["exams"])
admin_router = APIRouter(prefix="/exam-pathways", tags=["exams"])

_owner = require_roles(UserRole.SUPER_ADMIN)


@portal_router.get("")
def browse(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return exams.for_student(db, student)


class FollowIn(BaseModel):
    following: bool


@portal_router.put("/{exam_id}/follow")
def follow(exam_id: int, payload: FollowIn, student: Student = Depends(get_current_student),
           db: Session = Depends(get_db)):
    e = db.get(ExamPathway, exam_id)
    if e is None or e.status != "published":
        raise HTTPException(status_code=404, detail="Not found")
    return {"following": exams.set_follow(db, student, e, payload.following)}


# --- Platform owner -----------------------------------------------------------------


def _url(v: Optional[str]) -> Optional[str]:
    v = (v or "").strip()
    if v and not v.lower().startswith(("http://", "https://")):
        raise ValueError("Links must start with http:// or https://")
    return v or None


class ExamIn(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=80)
    full_name: Optional[str] = Field(default=None, max_length=200)
    conducting_body: Optional[str] = Field(default=None, max_length=200)
    category: Optional[Literal[CATEGORIES]] = None  # type: ignore[valid-type]
    leads_to: Optional[str] = Field(default=None, max_length=1000)
    who_for: Optional[str] = Field(default=None, max_length=1000)
    disciplines: Optional[list[str]] = Field(default=None, max_length=10)
    pattern: Optional[str] = Field(default=None, max_length=1500)
    usual_timing: Optional[str] = Field(default=None, max_length=300)
    official_url: Optional[str] = Field(default=None, max_length=500)
    resources: Optional[list[dict]] = Field(default=None, max_length=10)
    cycle_label: Optional[str] = Field(default=None, max_length=80)
    cycle_dates: Optional[str] = Field(default=None, max_length=300)
    cycle_registration: Optional[str] = Field(default=None, max_length=300)
    cycle_url: Optional[str] = Field(default=None, max_length=500)
    cycle_checked_on: Optional[date] = None
    status: Optional[Literal["published", "hidden"]] = None
    sort_order: Optional[int] = Field(default=None, ge=0, le=10_000)

    @field_validator("official_url", "cycle_url")
    @classmethod
    def _links(cls, v):
        return _url(v)

    @field_validator("disciplines")
    @classmethod
    def _disciplines(cls, v):
        if v is None:
            return v
        bad = [d for d in v if d not in DISCIPLINES]
        if bad:
            raise ValueError(f"unknown discipline {bad[0]!r}")
        return list(dict.fromkeys(v)) or ["any"]


class NewExamIn(ExamIn):
    name: str = Field(min_length=2, max_length=80)


@admin_router.get("")
def admin_list(db: Session = Depends(get_db), _: User = Depends(_owner)):
    exams.ensure_catalogue(db)
    rows = db.query(ExamPathway).order_by(ExamPathway.sort_order, ExamPathway.name).all()
    return {"items": [exams.to_admin(e) for e in rows], "ai_available": bool(settings.ANTHROPIC_API_KEY.strip())}


def _slug(name: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "exam"


@admin_router.post("", status_code=201)
def create(payload: NewExamIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    slug = _slug(payload.name)
    if db.query(ExamPathway).filter(ExamPathway.slug == slug).first():
        raise HTTPException(status_code=409, detail=f"{payload.name} is already listed.")
    e = ExamPathway(slug=slug, name=payload.name.strip(), status="published", updated_by_id=user.id)
    exams.apply(e, payload.model_dump(exclude_unset=True))
    db.add(e)
    db.commit()
    return exams.to_admin(e)


@admin_router.put("/{exam_id}")
def update(exam_id: int, payload: ExamIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    e = db.get(ExamPathway, exam_id)
    if e is None:
        raise HTTPException(status_code=404, detail="Not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("name") is None:
        data.pop("name", None)
    exams.apply(e, data)
    e.updated_by_id = user.id
    db.commit()
    return exams.to_admin(e)


@admin_router.delete("/{exam_id}", status_code=204)
def delete(exam_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    """Removes a custom exam. A catalogue exam comes back on the next read -
    hide it instead to keep it from students."""
    e = db.get(ExamPathway, exam_id)
    if e is None:
        raise HTTPException(status_code=404, detail="Not found")
    if e.slug in {c["slug"] for c in exams.CATALOGUE}:
        raise HTTPException(status_code=409, detail="This exam is part of the starting catalogue. Hide it instead.")
    db.delete(e)
    db.commit()


@admin_router.post("/{exam_id}/check-cycle")
def check_cycle(exam_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    """Draft this year's cycle from the official pages, for the owner to check
    and save. Costs credit (a few searches)."""
    e = db.get(ExamPathway, exam_id)
    if e is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        fields, meta = ai_service.check_exam_cycle(name=e.name, full_name=e.full_name,
                                                   conducting_body=e.conducting_body, official_url=e.official_url,
                                                   today=local_today())
    except ai_service.ScanUnavailable as exc:
        logger.warning("Exam cycle check for %s failed: %s", e.name, exc)
        raise HTTPException(status_code=503, detail="Could not check right now. Check the AI key and credit, then try again.")
    if fields.get("cycle_url"):
        fields["cycle_checked_on"] = local_today().isoformat()
    return {"fields": fields, "sources": meta.get("sources") or [], "dropped_links": meta.get("dropped") or []}
