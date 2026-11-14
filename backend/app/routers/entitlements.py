"""Plans: what a student sees of theirs, and how the platform owner grants them.

Apart from buying a plan (routers.payments), grants are a commercial decision
- so they are the super admin's alone. A college's
staff cannot raise their own students' plan.
"""

from datetime import date, datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student, require_roles
from app.core.timeutil import local_today
from app.models.college import College
from app.models.entitlement import ADMIN, PlanGrant
from app.models.hiring import HiringOrg
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import entitlements

portal_router = APIRouter(prefix="/portal/me/subscription", tags=["entitlements"])
admin_router = APIRouter(prefix="/entitlements", tags=["entitlements"])

_owner = require_roles(UserRole.SUPER_ADMIN)


@portal_router.get("")
def my_subscription(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return entitlements.summary(db, student)


def _grant_out(g: PlanGrant, db: Session) -> dict:
    student = db.get(Student, g.student_id) if g.student_id else None
    college = db.get(College, g.college_id or (student.college_id if student else None)) \
        if (g.college_id or (student and student.college_id)) else None
    org = db.get(HiringOrg, g.org_id) if g.org_id else None
    today = local_today()
    active = (g.revoked_at is None and g.starts_on <= today and (g.ends_on is None or g.ends_on >= today))
    return {
        "id": g.id, "plan": g.plan,
        "scope": "student" if g.student_id else "company" if g.org_id else "college",
        "company": {"id": org.id, "name": org.name} if org else None,
        "college": {"id": college.id, "name": college.name} if college else None,
        "student": ({"id": student.id, "name": student.full_name, "roll_number": student.roll_number}
                    if student else None),
        "starts_on": g.starts_on.isoformat(), "ends_on": g.ends_on.isoformat() if g.ends_on else None,
        "note": g.note, "source": g.source, "active": active,
        "revoked_at": g.revoked_at.isoformat() if g.revoked_at else None,
        "created_at": g.created_at.isoformat(),
    }


@admin_router.get("/grants")
def list_grants(include_ended: bool = False, db: Session = Depends(get_db), _: User = Depends(_owner)):
    rows = db.query(PlanGrant).order_by(PlanGrant.created_at.desc()).limit(500).all()
    out = [_grant_out(g, db) for g in rows]
    return out if include_ended else [g for g in out if g["active"] or (g["revoked_at"] is None
                                                                         and g["starts_on"] > local_today().isoformat())]


class GrantIn(BaseModel):
    plan: Literal["premium", "gold"]
    college_id: Optional[int] = None
    #: A single student: by id, or by college + roll number.
    student_id: Optional[int] = None
    roll_number: Optional[str] = Field(default=None, max_length=60)
    #: Length, in months; omit (with no ends_on) for "until revoked".
    months: Optional[int] = Field(default=None, ge=1, le=60)
    ends_on: Optional[date] = None
    note: Optional[str] = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _one_target(self):
        if not self.college_id and not self.student_id:
            raise ValueError("Choose a college, or a student.")
        if self.roll_number and not self.college_id:
            raise ValueError("A roll number needs its college.")
        if self.months and self.ends_on:
            raise ValueError("Give a length in months or an end date, not both.")
        return self


@admin_router.post("/grants", status_code=201)
def create_grant(payload: GrantIn, db: Session = Depends(get_db), user: User = Depends(_owner)):
    today = local_today()
    student = None
    if payload.student_id:
        student = db.get(Student, payload.student_id)
    elif payload.roll_number:
        student = (db.query(Student)
                   .filter(Student.college_id == payload.college_id,
                           Student.roll_number == payload.roll_number.strip()).first())
    if (payload.student_id or payload.roll_number) and student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    if student is None and db.get(College, payload.college_id) is None:
        raise HTTPException(status_code=404, detail="College not found")

    if payload.months:
        ends = entitlements.add_months(today, payload.months)
    else:
        ends = payload.ends_on
    if ends is not None and ends < today:
        raise HTTPException(status_code=422, detail="The end date has already passed.")

    grant = PlanGrant(
        student_id=student.id if student else None,
        college_id=None if student else payload.college_id,
        plan=payload.plan, starts_on=today, ends_on=ends, source=ADMIN,
        note=(payload.note or "").strip() or None, granted_by_id=user.id,
    )
    db.add(grant)
    db.commit()
    return _grant_out(grant, db)


@admin_router.delete("/grants/{grant_id}", status_code=204)
def revoke_grant(grant_id: int, db: Session = Depends(get_db), _: User = Depends(_owner)):
    """Ends a grant now. Kept, stamped, so past entitlement stays answerable."""
    grant = db.get(PlanGrant, grant_id)
    if grant is None:
        raise HTTPException(status_code=404, detail="Not found")
    if grant.revoked_at is None:
        grant.revoked_at = datetime.utcnow()
        db.commit()
