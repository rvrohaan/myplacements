"""Recruiter access - two routers.

* ``/recruiters`` - staff: invite, list, switch off and re-invite a company's
  recruiters. Leadership for any company; a placement officer only for the
  companies allocated to them (the same rule as the company page itself).
* ``/recruiter``  - the recruiter: their company's drives at this college, the
  eligible students for each, and the shortlist.

A recruiter reaches a drive only through ``Recruiter.company_id`` and the
caller's own college, and a student only through eligibility for that drive -
never by an id they could swap in.
"""

import csv
import io
import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_staff, get_current_user
from app.core.roles import LEADERSHIP_ROLES
from app.core.security import get_password_hash
from app.models.college import College
from app.models.company import Company, HRContact
from app.models.drive import Drive, DriveParticipant, DriveStatus, ParticipantStatus
from app.models.recruiter import Recruiter
from app.models.student import Student
from app.models.user import User, UserRole
from app.routers.companies import _accessible_company
from app.schemas.user import InviteOut
from app.services import notify, recruiting
from app.services.invites import issue_and_deliver

staff_router = APIRouter(prefix="/recruiters", tags=["recruiters"], dependencies=[Depends(get_current_staff)])
recruiter_router = APIRouter(prefix="/recruiter", tags=["recruiters"])

INVITERS = LEADERSHIP_ROLES + (UserRole.PLACEMENT_OFFICER,)
OPEN_DRIVES = (DriveStatus.UPCOMING, DriveStatus.ONGOING)
MAX_BATCH = 500


def _cell(value) -> str:
    """A CSV cell that a spreadsheet will not execute. Names are typed by
    people; one starting with "=" would otherwise run as a formula in Excel."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


# ---------------------------------------------------------------------------
# Staff
# ---------------------------------------------------------------------------


def _recruiter_out(r: Recruiter) -> dict:
    u = r.user
    return {
        "id": r.id,
        "company_id": r.company_id,
        "name": u.full_name if u else None,
        "email": u.email if u else None,
        "designation": r.designation,
        "is_active": r.is_active and bool(u and u.is_active),
        "invite_pending": bool(u and u.must_reset_password),
        "last_seen_at": r.last_seen_at,
        "created_at": r.created_at,
    }


def _inviter(user: User) -> User:
    if user.role not in INVITERS:
        raise HTTPException(status_code=403, detail="Only placement leadership or the company's officer can manage recruiters")
    return user


@staff_router.get("")
def list_recruiters(company_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    company = _accessible_company(company_id, db, user)
    rows = db.query(Recruiter).filter(Recruiter.company_id == company.id).order_by(Recruiter.created_at.desc()).all()
    return {"recruiters": [_recruiter_out(r) for r in rows], "can_manage": user.role in INVITERS}


class RecruiterIn(BaseModel):
    company_id: int
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    designation: Optional[str] = Field(default=None, max_length=120)
    hr_contact_id: Optional[int] = None


@staff_router.post("", status_code=201)
def invite_recruiter(payload: RecruiterIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _inviter(user)
    company = _accessible_company(payload.company_id, db, user)
    if company.college_id != user.college_id:
        raise HTTPException(status_code=404, detail="Company not found")
    email = payload.email.lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=400, detail="That email already has an account")
    contact_id = None
    if payload.hr_contact_id:
        contact = db.query(HRContact).filter(HRContact.id == payload.hr_contact_id, HRContact.company_id == company.id).first()
        if not contact:
            raise HTTPException(status_code=404, detail="HR contact not found")
        contact_id = contact.id
    account = User(
        email=email, full_name=payload.full_name.strip(), role=UserRole.RECRUITER,
        hashed_password=get_password_hash(secrets.token_urlsafe(32)),
        college_id=user.college_id, must_reset_password=True,
    )
    db.add(account)
    db.flush()
    r = Recruiter(college_id=user.college_id, company_id=company.id, user_id=account.id,
                  designation=(payload.designation or "").strip() or None, hr_contact_id=contact_id,
                  created_by_id=user.id)
    db.add(r)
    issued = issue_and_deliver(db, account, user)
    db.commit()
    db.refresh(r)
    return {"recruiter": _recruiter_out(r), "invite": InviteOut(**vars(issued))}


def _staff_recruiter(db: Session, user: User, recruiter_id: int) -> Recruiter:
    r = db.query(Recruiter).filter(Recruiter.id == recruiter_id, Recruiter.college_id == user.college_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Recruiter not found")
    _accessible_company(r.company_id, db, user)  # an officer only for their own companies
    return r


class RecruiterUpdate(BaseModel):
    is_active: Optional[bool] = None
    designation: Optional[str] = Field(default=None, max_length=120)


@staff_router.put("/{recruiter_id}")
def update_recruiter(recruiter_id: int, payload: RecruiterUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Switching a recruiter off deactivates their login too, so an existing
    session stops working on its next request, not when it happens to expire."""
    _inviter(user)
    r = _staff_recruiter(db, user, recruiter_id)
    if payload.is_active is not None:
        r.is_active = payload.is_active
        if r.user:
            r.user.is_active = payload.is_active
    if payload.designation is not None:
        r.designation = payload.designation.strip() or None
    db.commit()
    db.refresh(r)
    return _recruiter_out(r)


@staff_router.post("/{recruiter_id}/invite", response_model=InviteOut)
def resend_invite(recruiter_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    _inviter(user)
    r = _staff_recruiter(db, user, recruiter_id)
    if not r.is_active:
        raise HTTPException(status_code=400, detail="Reactivate this recruiter first")
    issued = issue_and_deliver(db, r.user, user)
    db.commit()
    return InviteOut(**vars(issued))


# ---------------------------------------------------------------------------
# Recruiter
# ---------------------------------------------------------------------------


def get_current_recruiter(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Recruiter:
    if user.role != UserRole.RECRUITER:
        raise HTTPException(status_code=403, detail="Recruiter account required")
    r = db.query(Recruiter).filter(Recruiter.user_id == user.id, Recruiter.college_id == user.college_id).first()
    if not r or not r.is_active:
        raise HTTPException(status_code=403, detail="Recruiter access is switched off")
    now = datetime.utcnow()
    if r.last_seen_at is None or (now - r.last_seen_at).total_seconds() > 300:
        r.last_seen_at = now  # coarse on purpose: a write per request buys nothing
        db.commit()
    return r


def _drive(db: Session, r: Recruiter, drive_id: int) -> Drive:
    d = (
        db.query(Drive)
        .join(Company, Drive.company_id == Company.id)
        .filter(Drive.id == drive_id, Drive.company_id == r.company_id, Company.college_id == r.college_id)
        .first()
    )
    if not d or d.status == DriveStatus.CANCELLED:
        raise HTTPException(status_code=404, detail="Drive not found")
    return d


@recruiter_router.get("/me")
def recruiter_me(db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    college = db.get(College, r.college_id)
    return {
        "name": r.full_name, "designation": r.designation,
        "company": {"id": r.company_id, "name": r.company.name if r.company else None},
        "college": college.name if college else None,
    }


@recruiter_router.get("/drives")
def recruiter_drives(db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    drives = (
        db.query(Drive)
        .join(Company, Drive.company_id == Company.id)
        .filter(Drive.company_id == r.company_id, Company.college_id == r.college_id,
                Drive.status != DriveStatus.CANCELLED)
        .order_by(Drive.drive_date.desc().nullsfirst())
        .all()
    )
    out = []
    for d in drives:
        counts = dict(
            db.query(DriveParticipant.status, func.count(DriveParticipant.id))
            .filter(DriveParticipant.drive_id == d.id).group_by(DriveParticipant.status).all()
        )
        out.append({
            "id": d.id, "job_role": d.job_role, "drive_date": d.drive_date, "status": d.status,
            "mode": d.mode, "location": d.location, "ctc_offered": d.ctc_offered,
            "min_cgpa": d.min_cgpa, "max_backlogs": d.max_backlogs, "eligible_branches": d.eligible_branches,
            "open": d.status in OPEN_DRIVES,
            "eligible": len(recruiting.eligible_students(db, d)) if d.status in OPEN_DRIVES else None,
            "applied": sum(counts.values()),
            "shortlisted": counts.get(ParticipantStatus.SHORTLISTED, 0),
        })
    return out


@recruiter_router.get("/drives/{drive_id}/candidates")
def drive_candidates(drive_id: int, db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    d = _drive(db, r, drive_id)
    if d.status not in OPEN_DRIVES:
        raise HTTPException(status_code=400, detail="This drive is closed")
    rows, basis = recruiting.candidates(db, d)
    return {
        "drive": {"id": d.id, "job_role": d.job_role, "min_cgpa": d.min_cgpa, "max_backlogs": d.max_backlogs,
                  "eligible_branches": d.eligible_branches, "status": d.status},
        "requirements": basis["requirements"],
        "requirements_source": basis["source"],
        "candidates": rows,
    }


def _eligible_student(db: Session, r: Recruiter, d: Drive, student_id: int) -> Student:
    s = db.query(Student).filter(Student.id == student_id, Student.college_id == r.college_id).first()
    in_pipeline = s and db.query(DriveParticipant).filter(
        DriveParticipant.drive_id == d.id, DriveParticipant.student_id == s.id).first()
    # Eligible now, or already in this drive's pipeline (e.g. placed since).
    if not s or not (recruiting.is_eligible(d, s) or in_pipeline):
        raise HTTPException(status_code=404, detail="Student not found")
    return s


@recruiter_router.get("/drives/{drive_id}/candidates/{student_id}")
def candidate_profile(drive_id: int, student_id: int, db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    d = _drive(db, r, drive_id)
    return recruiting.profile(db, d, _eligible_student(db, r, d, student_id))


class StudentIds(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=MAX_BATCH)


@recruiter_router.post("/drives/{drive_id}/shortlist")
def shortlist(drive_id: int, payload: StudentIds, db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    """Shortlist eligible students. A student who applied moves to shortlisted;
    one who did not is added straight to the drive as shortlisted. Students
    already further along (or out of the process) are left exactly as they are."""
    d = _drive(db, r, drive_id)
    if d.status not in OPEN_DRIVES:
        raise HTTPException(status_code=400, detail="This drive is closed")
    wanted = set(payload.student_ids)
    eligible = {s.id: s for s in recruiting.eligible_students(db, d) if s.id in wanted}
    existing = {
        p.student_id: p for p in db.query(DriveParticipant).filter(
            DriveParticipant.drive_id == d.id, DriveParticipant.student_id.in_(wanted))
    }
    now = datetime.utcnow()
    added = moved = unchanged = 0
    for sid in wanted:
        p = existing.get(sid)
        if p is None:
            s = eligible.get(sid)
            if s is None:
                unchanged += 1  # not eligible, or not in this college: silently not theirs to add
                continue
            db.add(DriveParticipant(drive_id=d.id, student_id=sid, status=ParticipantStatus.SHORTLISTED,
                                    resume_url=s.resume_url, source="recruiter",
                                    shortlisted_by_id=r.user_id, shortlisted_at=now))
            added += 1
        elif p.status == ParticipantStatus.REGISTERED:
            p.status = ParticipantStatus.SHORTLISTED
            p.shortlisted_by_id, p.shortlisted_at = r.user_id, now
            moved += 1
        else:
            unchanged += 1
    if added or moved:
        notify.recruiter_shortlisted(db, drive=d, recruiter_name=r.full_name, added=added + moved, actor=r.user)
    db.commit()
    return {"shortlisted": added + moved, "added_without_applying": added, "unchanged": unchanged}


@recruiter_router.post("/drives/{drive_id}/unshortlist")
def unshortlist(drive_id: int, payload: StudentIds, db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    """Undo a shortlisting, but only one that has not moved on. A student the
    recruiter added who never applied leaves the drive; one who applied goes
    back to registered."""
    d = _drive(db, r, drive_id)
    if d.status not in OPEN_DRIVES:
        raise HTTPException(status_code=400, detail="This drive is closed")
    removed = reverted = 0
    for p in db.query(DriveParticipant).filter(
        DriveParticipant.drive_id == d.id, DriveParticipant.student_id.in_(set(payload.student_ids)),
        DriveParticipant.status == ParticipantStatus.SHORTLISTED,
    ):
        if p.source == "recruiter" and not p.round_results:
            db.delete(p)
            removed += 1
        else:
            p.status = ParticipantStatus.REGISTERED
            p.shortlisted_by_id = p.shortlisted_at = None
            reverted += 1
    db.commit()
    return {"removed": removed, "reverted": reverted}


@recruiter_router.get("/drives/{drive_id}/shortlist.csv")
def shortlist_csv(drive_id: int, db: Session = Depends(get_db), r: Recruiter = Depends(get_current_recruiter)):
    d = _drive(db, r, drive_id)
    rows = (
        db.query(DriveParticipant)
        .filter(DriveParticipant.drive_id == d.id,
                DriveParticipant.status.notin_([ParticipantStatus.REGISTERED, ParticipantStatus.REJECTED,
                                                ParticipantStatus.WITHDRAWN]))
        .all()
    )
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Name", "Branch", "Batch", "CGPA", "Backlogs", "Status", "Applied themselves"])
    for p in sorted(rows, key=lambda p: (p.student.full_name or "") if p.student else ""):
        s = p.student
        if not s:
            continue
        w.writerow([_cell(s.full_name), _cell(s.branch), s.batch_year, s.cgpa if s.cgpa is not None else "",
                    s.backlogs or 0, p.status.value, "no" if p.source == "recruiter" else "yes"])
    safe_role = "".join(ch if ch.isalnum() else "-" for ch in d.job_role)[:40]
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="shortlist-{safe_role}-{d.id}.csv"'},
    )
