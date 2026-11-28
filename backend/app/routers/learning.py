"""The learning library (``services.learning``).

* Students - with a college or without - browse it at ``/portal/learning``,
  get resources picked for the skills their target roles still need, and mark
  what they've saved, started or finished. Free.
* The platform owner curates it from the console at ``/learning-resources``.
"""

import re
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student, require_roles
from app.models.learning import KINDS, LEVELS, LearningResource
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import learning

portal_router = APIRouter(prefix="/portal/learning", tags=["learning"])
admin_router = APIRouter(prefix="/learning-resources", tags=["learning"])

_owner = require_roles(UserRole.SUPER_ADMIN)


@portal_router.get("")
def browse(
    q: Optional[str] = Query(default=None, max_length=120),
    skill: Optional[str] = Query(default=None, max_length=80),
    kind: Optional[str] = Query(default=None, max_length=16),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    return learning.browse(db, student, q=q, skill=skill, kind=kind)


class StateIn(BaseModel):
    state: Optional[Literal["saved", "started", "done"]] = None


@portal_router.put("/{resource_id}/state")
def set_state(resource_id: int, payload: StateIn, student: Student = Depends(get_current_student),
              db: Session = Depends(get_db)):
    r = db.get(LearningResource, resource_id)
    if r is None or r.status != "published":
        raise HTTPException(status_code=404, detail="Not found")
    learning.set_state(db, student, r, payload.state)
    return {"id": r.id, "state": payload.state}


# --- Console ----------------------------------------------------------------------


class ResourceIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    provider: Optional[str] = Field(default=None, max_length=120)
    url: str = Field(min_length=8, max_length=500)
    kind: Literal[KINDS] = "course"  # type: ignore[valid-type]
    level: Literal[LEVELS] = "any"  # type: ignore[valid-type]
    about: Optional[str] = Field(default=None, max_length=1000)
    skills: list[str] = Field(default_factory=list, max_length=15)
    hours: Optional[int] = Field(default=None, ge=1, le=1000)
    cost: Literal["free", "free_certificate_paid"] = "free"
    status: Literal["published", "draft"] = "published"
    sort_order: int = Field(default=100, ge=0, le=10000)

    @field_validator("url")
    @classmethod
    def _url(cls, v):
        v = v.strip()
        if not re.match(r"^https://[^\s/]+\.[^\s]+$", v):
            raise ValueError("Use the full https:// link.")
        return v

    @field_validator("skills")
    @classmethod
    def _skills(cls, v):
        out = []
        for s in v:
            s = s.strip()[:60]
            if s and s.lower() not in {x.lower() for x in out}:
                out.append(s)
        return out


@admin_router.get("")
def admin_list(db: Session = Depends(get_db), _: User = Depends(_owner)):
    learning.ensure_catalogue(db)
    rows = db.query(LearningResource).order_by(LearningResource.sort_order, LearningResource.title).all()
    return {"resources": [learning.to_admin(r) for r in rows]}


def _slug(db: Session, title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "resource"
    slug, n = base, 2
    while db.query(LearningResource.id).filter(LearningResource.slug == slug).first():
        slug, n = f"{base}-{n}", n + 1
    return slug


@admin_router.post("", status_code=201)
def create(payload: ResourceIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    r = LearningResource(slug=_slug(db, payload.title), **payload.model_dump(), updated_by_id=user.id)
    db.add(r)
    db.commit()
    return learning.to_admin(r)


@admin_router.put("/{resource_id}")
def update(resource_id: int, payload: ResourceIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    r = db.get(LearningResource, resource_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Not found")
    for k, v in payload.model_dump().items():
        setattr(r, k, v)
    r.updated_by_id = user.id
    db.commit()
    return learning.to_admin(r)


@admin_router.delete("/{resource_id}", status_code=204)
def delete(resource_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    r = db.get(LearningResource, resource_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Not found")
    if learning.is_catalogue(r.slug):
        raise HTTPException(status_code=409, detail="This one is from the starting list. Hide it (set it to draft) instead.")
    db.delete(r)
    db.commit()
