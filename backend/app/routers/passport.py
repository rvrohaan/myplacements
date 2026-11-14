"""Placement passport: the student manages it in the portal, a recruiter opens
it from a link with no account.

The public read is tenant-bound like an invite link: the token must belong to a
student of the college whose subdomain the request came in on, so a token
pasted onto another college's host is simply not found.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student
from app.core.tenant import get_optional_college, is_student_host
from app.models.college import College
from app.models.student import Student
from app.services import passport

router = APIRouter(prefix="/portal/me/passport", tags=["passport"])
public_router = APIRouter(prefix="/passport", tags=["passport"])


def _mine(db: Session, student: Student) -> dict:
    return {
        "enabled": bool(student.passport_token),
        "token": student.passport_token,
        "views": student.passport_views or 0,
        "settings": passport.settings_of(student),
        "preview": passport.build(db, student),
    }


@router.get("")
def my_passport(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return _mine(db, student)


@router.post("")
def share_my_passport(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """Turn the link on - or, if it is on, replace it, which kills the old link
    everywhere it was sent. That is the only way to take back a shared link."""
    student.passport_token = passport.new_token()
    student.passport_views = 0
    db.commit()
    return _mine(db, student)


@router.delete("")
def stop_sharing(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    student.passport_token = None
    db.commit()
    return _mine(db, student)


class PassportSettings(BaseModel):
    show_cgpa: bool = True
    show_links: bool = True
    show_resume: bool = False


@router.put("/settings")
def update_settings(
    payload: PassportSettings,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    student.passport_settings = payload.model_dump()
    db.commit()
    return _mine(db, student)


@public_router.get("/{token}")
def view_passport(
    token: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    college: College | None = Depends(get_optional_college),
):
    """Public: the token in the URL is the credential. A college's passports
    open on its own host; an independent student's on the student portal -
    never one on the other's."""
    if college is not None:
        scope = Student.college_id == college.id
    elif is_student_host(request):
        scope = Student.college_id.is_(None)
    else:
        raise HTTPException(status_code=404, detail="This passport link is not valid or has been turned off")
    student = (
        db.query(Student).filter(Student.passport_token == token, scope).first()
        if token else None
    )
    if not student:
        raise HTTPException(status_code=404, detail="This passport link is not valid or has been turned off")
    # Read-only for the viewer, but counting the view is a write - not worth
    # touching updated_at for, which the passport shows as "last updated".
    # updated_at is set to itself so its onupdate hook does not fire.
    db.query(Student).filter(Student.id == student.id).update(
        {Student.passport_views: func.coalesce(Student.passport_views, 0) + 1,
         Student.updated_at: Student.updated_at},
        synchronize_session=False,
    )
    db.commit()
    db.refresh(student)
    # A shared link should never be cached by an intermediary after it is revoked.
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex"
    return passport.build(db, student)
