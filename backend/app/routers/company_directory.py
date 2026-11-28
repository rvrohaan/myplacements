"""The national company directory (``services.company_directory``).

* Students - with a college or without - browse published profiles at
  ``/portal/directory``.
* The platform owner curates them from the console at ``/company-directory``:
  draft from the colleges' records (free), draft one from the company's own
  site with AI (costs credit, and is only a suggestion for the form), edit,
  publish, hide.
"""

import logging
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_student, require_roles
from app.models.company_directory import PROFILE_STATUSES, CompanyProfile
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import ai_service
from app.services import company_directory as directory
from app.services.tech_radar import company_key

logger = logging.getLogger(__name__)

portal_router = APIRouter(prefix="/portal/directory", tags=["company-directory"])
admin_router = APIRouter(prefix="/company-directory", tags=["company-directory"])

_owner = require_roles(UserRole.SUPER_ADMIN)


# --- Students ----------------------------------------------------------------------


@portal_router.get("")
def browse(
    q: Optional[str] = Query(default=None, max_length=80),
    sector: Optional[str] = Query(default=None, max_length=120),
    location: Optional[str] = Query(default=None, max_length=80),
    offset: int = Query(default=0, ge=0, le=100_000),
    student: Student = Depends(get_current_student),
    db: Session = Depends(get_db),
):
    """Browsing and searching is free; opening a full profile spends the
    month's allowance (see ``profile``)."""
    return {**directory.search(db, q=q, sector=sector, location=location, offset=offset),
            "sectors": directory.sectors(db),
            "access": directory.access(db, student),
            "opened": sorted(directory.opened_this_month(db, student))}


@portal_router.get("/{profile_id}")
def profile(profile_id: int, student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    p = db.get(CompanyProfile, profile_id)
    if p is None or p.status != "published":
        raise HTTPException(status_code=404, detail="Not found")
    return directory.open_profile(db, p, student)


# --- Platform owner ---------------------------------------------------------------


class ProfileIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=200)
    sector: Optional[str] = Field(default=None, max_length=120)
    about: Optional[str] = Field(default=None, max_length=2000)
    products_services: Optional[str] = Field(default=None, max_length=2000)
    headquarters: Optional[str] = Field(default=None, max_length=160)
    locations: Optional[str] = Field(default=None, max_length=1000)
    size: Optional[str] = Field(default=None, max_length=60)
    tech_stack: Optional[str] = Field(default=None, max_length=1000)
    website: Optional[str] = Field(default=None, max_length=500)
    careers_url: Optional[str] = Field(default=None, max_length=500)
    engineering_blog_url: Optional[str] = Field(default=None, max_length=500)
    recruitment_channels: Optional[list[dict]] = Field(default=None, max_length=30)
    status: Optional[Literal["draft", "published", "hidden"]] = None

    @field_validator("website", "careers_url", "engineering_blog_url")
    @classmethod
    def _link(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip()
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("Links must start with http:// or https://")
        return v or None


class NewProfileIn(ProfileIn):
    name: str = Field(min_length=1, max_length=200)


class BulkStatusIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    status: Literal["draft", "published", "hidden"]


def _set_channels(p: CompanyProfile, data: dict) -> None:
    """Validate and store channels when the form sent them, against the
    website the profile will have after this save."""
    if "recruitment_channels" not in data:
        return
    channels, problems = directory.clean_channels(data["recruitment_channels"] or [], p.website)
    if problems:
        raise HTTPException(status_code=422, detail=" ".join(problems))
    p.recruitment_channels = channels


def _get(db: Session, profile_id: int) -> CompanyProfile:
    p = db.get(CompanyProfile, profile_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Not found")
    return p


@admin_router.get("")
def admin_list(
    q: Optional[str] = Query(default=None, max_length=80),
    status: Optional[Literal["draft", "published", "hidden"]] = None,
    db: Session = Depends(get_db),
    _: User = Depends(_owner),
):
    query = db.query(CompanyProfile)
    if status:
        query = query.filter(CompanyProfile.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(or_(CompanyProfile.name.ilike(like), CompanyProfile.sector.ilike(like)))
    rows = query.order_by(func.lower(CompanyProfile.name)).limit(1000).all()
    counts = dict(db.query(CompanyProfile.status, func.count(CompanyProfile.id))
                  .group_by(CompanyProfile.status).all())
    return {"items": [directory.to_admin(p) for p in rows],
            "counts": {s: counts.get(s, 0) for s in PROFILE_STATUSES},
            "ai_available": bool(settings.ANTHROPIC_API_KEY.strip())}


@admin_router.post("/import")
def import_from_colleges(db: Session = Depends(get_db), user: User = Depends(_owner)):
    return directory.import_from_colleges(db, user.id)


@admin_router.post("", status_code=201)
def create(payload: NewProfileIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    key = company_key(payload.name)
    if not key:
        raise HTTPException(status_code=422, detail="Give the company a name.")
    clash = db.query(CompanyProfile).filter(CompanyProfile.company_key == key).first()
    if clash:
        raise HTTPException(status_code=409, detail=f"“{clash.name}” is already in the directory.")
    p = CompanyProfile(company_key=key, name=payload.name.strip(), source="admin",
                       status=payload.status or "draft", updated_by_id=user.id)
    data = payload.model_dump(exclude_unset=True, exclude={"status"})
    directory.apply_fields(p, data)
    _set_channels(p, data)
    db.add(p)
    db.commit()
    return directory.to_admin(p)


@admin_router.put("/{profile_id}")
def update(profile_id: int, payload: ProfileIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    p = _get(db, profile_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("name"):
        key = company_key(data["name"])
        clash = (db.query(CompanyProfile)
                 .filter(CompanyProfile.company_key == key, CompanyProfile.id != p.id).first())
        if not key or clash:
            raise HTTPException(status_code=409, detail=f"“{clash.name}” is already in the directory."
                                if clash else "Give the company a name.")
        p.company_key = key
    directory.apply_fields(p, data)
    _set_channels(p, data)
    if payload.status:
        p.status = payload.status
    p.updated_by_id = user.id
    db.commit()
    return directory.to_admin(p)


@admin_router.post("/status")
def bulk_status(payload: BulkStatusIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    n = (db.query(CompanyProfile).filter(CompanyProfile.id.in_(payload.ids))
         .update({CompanyProfile.status: payload.status, CompanyProfile.updated_by_id: user.id,
                  CompanyProfile.updated_at: datetime.utcnow()}, synchronize_session=False))
    db.commit()
    return {"updated": n}


@admin_router.delete("/{profile_id}", status_code=204)
def delete(profile_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    db.delete(_get(db, profile_id))
    db.commit()


@admin_router.post("/{profile_id}/draft")
def ai_draft(profile_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    """A suggested profile from the company's own pages - returned for the
    owner to review in the form, never saved by itself. Costs credit (a few
    searches; roughly ₹10-25 a company)."""
    p = _get(db, profile_id)
    try:
        fields, meta = ai_service.describe_company(company=p.name, website=p.website)
    except ai_service.ScanUnavailable as exc:
        logger.warning("Directory draft for %s failed: %s", p.name, exc)
        raise HTTPException(status_code=503, detail="Could not draft this profile right now. "
                                                    "Check the AI key and credit, then try again.")
    # Emails on someone else's domain, unknown kinds: dropped, not offered.
    fields["recruitment_channels"], _ = directory.clean_channels(
        fields.get("recruitment_channels") or [], fields.get("website") or p.website, strict=False)
    p.ai_drafted_at = datetime.utcnow()
    p.sources = meta.get("sources") or []
    db.commit()
    return {"fields": fields, "sources": p.sources, "dropped_links": meta.get("dropped") or []}
