"""The open recruiter portal, and the switches that decide who it can see.

* ``/talent``: employers (recruiters.myplacements.in). Their own account any
  time; searching, opening profiles and the shortlist only once the platform
  owner has approved their company.
* ``/portal/me/visibility``: a student turns "Let recruiters find me" on or
  off, and sees which companies opened their profile.
* ``/colleges/current/open-recruiters``: a college's leadership decide whether
  their students may opt in at all.
* ``/hiring/orgs``: the platform owner approves, rejects or suspends companies.

See ``services.talent`` for the rules themselves.
"""

from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.links import recruiter_url
from app.core.deps import get_current_student, get_current_user, require_roles
from app.core.roles import LEADERSHIP_ROLES
from app.core.tenant import get_current_college
from app.models.college import College
from app.models.hiring import (
    APPROVED,
    ORG_STATUSES,
    PENDING,
    REJECTED,
    SUSPENDED,
    Employer,
    HiringOrg,
    ProfileUnlock,
    ShortlistEntry,
)
from app.models.student import Student
from app.models.user import User, UserRole
from app.services import notifications, payments, talent
from app.services.payments import PaymentError
from app.services.talent import ViewsExhausted

employer_router = APIRouter(prefix="/talent", tags=["talent"])
student_router = APIRouter(prefix="/portal/me/visibility", tags=["talent"])
college_router = APIRouter(prefix="/colleges/current/open-recruiters", tags=["talent"])
admin_router = APIRouter(prefix="/hiring", tags=["talent"])

_owner = require_roles(UserRole.SUPER_ADMIN)
_leadership = require_roles(*LEADERSHIP_ROLES)


# --- Employers ------------------------------------------------------------------


def get_employer(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Employer:
    if user.role != UserRole.EMPLOYER:
        raise HTTPException(status_code=403, detail="Employer account required")
    employer = db.query(Employer).filter(Employer.user_id == user.id).first()
    if employer is None:
        raise HTTPException(status_code=404, detail="Employer profile not found")
    return employer


def get_approved_employer(employer: Employer = Depends(get_employer)) -> Employer:
    """Student data is for approved companies only."""
    status = employer.org.status
    if status == APPROVED:
        return employer
    detail = {
        PENDING: "Your company is awaiting approval. We'll email you once it's approved.",
        REJECTED: "Your company's account wasn't approved.",
        SUSPENDED: "Your company's account is suspended.",
    }.get(status, "Your company's account isn't active.")
    raise HTTPException(status_code=403, detail=detail)


@employer_router.get("/me")
def my_account(employer: Employer = Depends(get_employer), db: Session = Depends(get_db)):
    org = employer.org
    return {
        "name": employer.user.full_name, "email": employer.user.email, "job_title": employer.job_title,
        "org": talent.org_out(db, org),
        "colleagues": (db.query(func.count(Employer.id)).filter(Employer.org_id == org.id).scalar() or 1) - 1,
        "plan": talent.plan_summary(db, org),
    }


@employer_router.get("/search")
def search(
    skills: str = Query(default="", max_length=400, description="Comma-separated"),
    q: str = Query(default="", max_length=80),
    programme: str = Query(default="", max_length=80),
    college: str = Query(default="", max_length=120),
    graduation_from: Optional[int] = Query(default=None, ge=2000, le=2045),
    graduation_to: Optional[int] = Query(default=None, ge=2000, le=2045),
    verified_only: bool = False,
    employer: Employer = Depends(get_approved_employer),
    db: Session = Depends(get_db),
):
    return talent.search(db, employer.org, skills=skills.split(","), text=q, programme=programme,
                         college=college, graduation_from=graduation_from, graduation_to=graduation_to,
                         verified_only=verified_only)


def _student_in_pool(db: Session, student_id: int) -> Student:
    student = db.get(Student, student_id)
    # Same answer for "no such student" and "not available": whether someone
    # has an account is not the employer's business.
    if student is None or not talent.in_pool(db, student):
        raise HTTPException(status_code=404, detail="This profile isn't available.")
    return student


@employer_router.get("/students/{student_id}")
def open_profile(student_id: int, employer: Employer = Depends(get_approved_employer),
                 db: Session = Depends(get_db)):
    student = _student_in_pool(db, student_id)
    try:
        profile = talent.open_profile(db, employer.org, student, employer.user)
    except ViewsExhausted as e:
        raise HTTPException(status_code=402, detail=str(e))
    db.commit()
    return profile


class ShortlistIn(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


@employer_router.get("/shortlist")
def get_shortlist(employer: Employer = Depends(get_approved_employer), db: Session = Depends(get_db)):
    return talent.shortlist(db, employer.org)


@employer_router.put("/shortlist/{student_id}")
def add_to_shortlist(student_id: int, payload: ShortlistIn, employer: Employer = Depends(get_approved_employer),
                     db: Session = Depends(get_db)):
    _student_in_pool(db, student_id)
    entry = (db.query(ShortlistEntry)
             .filter(ShortlistEntry.org_id == employer.org_id, ShortlistEntry.student_id == student_id).first())
    if entry is None:
        entry = ShortlistEntry(org_id=employer.org_id, student_id=student_id, added_by_id=employer.user_id)
        db.add(entry)
    entry.note = (payload.note or "").strip() or None
    db.commit()
    return {"shortlisted": True, "note": entry.note}


@employer_router.delete("/shortlist/{student_id}", status_code=204)
def remove_from_shortlist(student_id: int, employer: Employer = Depends(get_approved_employer),
                          db: Session = Depends(get_db)):
    db.query(ShortlistEntry).filter(ShortlistEntry.org_id == employer.org_id,
                                    ShortlistEntry.student_id == student_id).delete()
    db.commit()


class CheckoutIn(BaseModel):
    plan: Literal["premium", "gold"]
    period: Literal["month", "year"]


@employer_router.get("/plan")
def my_plan(employer: Employer = Depends(get_employer), db: Session = Depends(get_db)):
    return talent.plan_summary(db, employer.org)


@employer_router.post("/plan/checkout")
def checkout(payload: CheckoutIn, employer: Employer = Depends(get_approved_employer),
             db: Session = Depends(get_db)):
    try:
        out = payments.start_checkout(db, payments.Buyer(org=employer.org, payer=employer.user),
                                      payload.plan, payload.period)
    except PaymentError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    db.commit()
    return out


@employer_router.post("/plan/orders/{order_id}/confirm")
def confirm_order(order_id: str, employer: Employer = Depends(get_employer), db: Session = Depends(get_db)):
    from app.models.payment import PaymentOrder

    order = (db.query(PaymentOrder)
             .filter(PaymentOrder.order_id == order_id, PaymentOrder.org_id == employer.org_id).first())
    if order is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        paid = payments.confirm(db, order)
    except PaymentError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    db.commit()
    return {"paid": paid, "plan": talent.plan_summary(db, employer.org)}


# --- Students -------------------------------------------------------------------


def _visibility(db: Session, student: Student) -> dict:
    views = (db.query(HiringOrg.name, ProfileUnlock.created_at)
             .join(HiringOrg, HiringOrg.id == ProfileUnlock.org_id)
             .filter(ProfileUnlock.student_id == student.id)
             .order_by(ProfileUnlock.created_at.desc()).limit(50).all())
    return {
        "open": bool(student.open_to_recruiters),
        "allowed": talent.college_allows(db, student),
        "since": student.open_to_recruiters_since.isoformat() if student.open_to_recruiters_since else None,
        "has_resume": bool(student.resume_url),
        "viewed_by": [{"company": name, "at": at.isoformat()} for name, at in views],
    }


@student_router.get("")
def my_visibility(student: Student = Depends(get_current_student), db: Session = Depends(get_db)):
    return _visibility(db, student)


class VisibilityIn(BaseModel):
    open: bool


@student_router.put("")
def set_visibility(payload: VisibilityIn, student: Student = Depends(get_current_student),
                   db: Session = Depends(get_db)):
    if payload.open and not talent.college_allows(db, student):
        raise HTTPException(status_code=409,
                            detail="Your college hasn't enabled this. Ask your placement office.")
    if payload.open and not student.open_to_recruiters:
        student.open_to_recruiters_since = datetime.utcnow()
    if not payload.open:
        student.open_to_recruiters_since = None
    student.open_to_recruiters = payload.open
    db.commit()
    return _visibility(db, student)


# --- Colleges -------------------------------------------------------------------


@college_router.get("")
def college_setting(college: College = Depends(get_current_college), _: User = Depends(_leadership),
                    db: Session = Depends(get_db)):
    opted_in = (db.query(func.count(Student.id))
                .filter(Student.college_id == college.id, Student.open_to_recruiters.is_(True)).scalar()) or 0
    return {"allowed": bool(college.allow_open_recruiters), "students_opted_in": opted_in}


class CollegeSettingIn(BaseModel):
    allowed: bool


@college_router.put("")
def set_college_setting(payload: CollegeSettingIn, college: College = Depends(get_current_college),
                        user: User = Depends(_leadership), db: Session = Depends(get_db)):
    if user.college_id != college.id:
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    # Switching it off hides every student at once (the pool checks it on each
    # read); their own choice is kept, so switching back on restores it.
    college.allow_open_recruiters = payload.allowed
    db.commit()
    return college_setting(college, user, db)


# --- Platform owner -------------------------------------------------------------


def _org_row(db: Session, org: HiringOrg) -> dict:
    people = db.query(User.full_name, User.email, Employer.job_title, User.email_verified_at) \
        .join(Employer, Employer.user_id == User.id).filter(Employer.org_id == org.id).all()
    return {
        **talent.org_out(db, org),
        "created_at": org.created_at.isoformat(),
        "reviewed_at": org.reviewed_at.isoformat() if org.reviewed_at else None,
        "people": [{"name": n, "email": e, "job_title": t, "confirmed": v is not None} for n, e, t, v in people],
        "profiles_opened": db.query(func.count(ProfileUnlock.id)).filter(ProfileUnlock.org_id == org.id).scalar() or 0,
        "plan": talent.plan_of(db, org)["plan"],
    }


@admin_router.get("/orgs")
def list_orgs(status: Optional[str] = None, _: User = Depends(_owner), db: Session = Depends(get_db)):
    q = db.query(HiringOrg)
    if status:
        q = q.filter(HiringOrg.status == status)
    return [_org_row(db, o) for o in q.order_by(HiringOrg.created_at.desc()).limit(500)]


class ReviewIn(BaseModel):
    status: Literal["approved", "rejected", "suspended", "pending"]
    note: Optional[str] = Field(default=None, max_length=1000)
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)


@admin_router.post("/orgs/{org_id}/review")
def review_org(org_id: int, payload: ReviewIn, user: User = Depends(_owner), db: Session = Depends(get_db)):
    org = db.get(HiringOrg, org_id)
    if org is None:
        raise HTTPException(status_code=404, detail="Not found")
    assert payload.status in ORG_STATUSES
    if payload.status in (REJECTED, SUSPENDED) and not (payload.note or "").strip():
        raise HTTPException(status_code=422, detail="Say why - the company is shown this note.")
    newly_approved = payload.status == APPROVED and org.status != APPROVED
    org.status = payload.status
    org.review_note = (payload.note or "").strip() or None
    if payload.name:
        org.name = " ".join(payload.name.split())
    org.reviewed_by_id = user.id
    org.reviewed_at = datetime.utcnow()
    db.commit()
    if newly_approved:
        for person in (db.query(User).join(Employer, Employer.user_id == User.id)
                       .filter(Employer.org_id == org.id, User.is_active.is_(True))):
            notifications.send_employer_approved_email(
                to=person.email, name=person.full_name, company=org.name, url=recruiter_url("/login"))
    return _org_row(db, org)
