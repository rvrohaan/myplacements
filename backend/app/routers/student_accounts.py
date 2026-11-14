"""Sign-up for students who belong to no college (students.myplacements.in).

A college's students are provisioned by the college; these students arrive on
their own, so they register themselves and prove their email by a link before
the account works. Everything here answers only on the student host.

Two rules run through it:

* **Never say whether an email is registered.** Sign-up, resend and forgot all
  return the same response whatever the address, so the form cannot be used to
  find out who has an account.
* **One live link per account**, as for invites: a fresh link revokes the last
  (``services.invites.issue_invite``), and links are re-sent at most once a
  minute so the form cannot be used to flood someone's inbox.
"""

import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.links import student_url
from app.core.security import create_access_token, get_password_hash
from app.core.tenant import is_student_host
from app.models.invite import InvitePurpose, UserInvite
from app.models.student import Student
from app.models.user import User, UserRole
from app.schemas.user import Token, UserOut
from app.services import notifications
from app.services.invites import (
    expiry_hours_for,
    is_independent_student,
    issue_and_deliver,
    issue_invite,
    resolve_invite,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/student", tags=["student-accounts"])

RESEND_AFTER = timedelta(seconds=60)
ACCEPTED = {"status": "check_email",
            "message": "If that address can be used, we've sent it a link. Check your inbox (and spam)."}
_BAD_LINK = HTTPException(status_code=400,
                          detail="This link is invalid or has expired. Sign in, or ask for a new link.")


def _student_host(request: Request) -> None:
    if not is_student_host(request):
        raise HTTPException(status_code=404, detail="Not found")


def _find(db: Session, email: str) -> User | None:
    return db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()


def _recently_sent(db: Session, user: User, purpose: InvitePurpose) -> bool:
    last = (db.query(UserInvite.created_at)
            .filter(UserInvite.user_id == user.id, UserInvite.purpose == purpose.value)
            .order_by(UserInvite.created_at.desc()).first())
    return bool(last and last[0] and last[0] > datetime.utcnow() - RESEND_AFTER)


def _send_verification(db: Session, user: User, link=student_url) -> None:
    """``link`` builds the URL on the portal the account belongs to (the
    recruiter portal reuses this)."""
    if _recently_sent(db, user, InvitePurpose.VERIFY):
        return
    invite, raw = issue_invite(db, user, purpose=InvitePurpose.VERIFY)
    url = link(f"/verify-email/{raw}")
    invite.email_status = notifications.send_verification_email(
        to=user.email, name=user.full_name, url=url, expires_hours=expiry_hours_for(user))
    if invite.email_status == notifications.SKIPPED:
        # Skipped only with no email provider (local development) or for the
        # platform's own never-deliverable placeholder domain - never for a
        # real person's address while Resend is set up.
        logger.warning("Email not sent (no provider, or a placeholder address); verification link for %s: %s", user.email, url)


class SignupIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    #: Field of study - "Computer Science", "Mechanical", "Commerce".
    branch: str = Field(min_length=2, max_length=80)
    graduation_year: int = Field(ge=2000, le=2045)
    programme: str | None = Field(default=None, max_length=80)


@router.post("/signup", status_code=202)
def signup(payload: SignupIn, request: Request, db: Session = Depends(get_db)):
    _student_host(request)
    existing = _find(db, payload.email)
    if existing is not None:
        # Same answer either way. An unconfirmed sign-up gets its link again;
        # anyone else is told nothing here.
        if is_independent_student(existing) and existing.email_verified_at is None:
            _send_verification(db, existing)
            db.commit()
        return ACCEPTED

    user = User(
        email=payload.email.strip().lower(), full_name=" ".join(payload.full_name.split()),
        hashed_password=get_password_hash(payload.password), role=UserRole.STUDENT,
        college_id=None, is_active=False,
    )
    db.add(user)
    db.flush()
    db.add(Student(
        user_id=user.id, college_id=None, roll_number=None,
        branch=" ".join(payload.branch.split()), batch_year=payload.graduation_year,
        programme=(payload.programme or "").strip() or None,
    ))
    _send_verification(db, user)
    db.commit()
    return ACCEPTED


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


@router.post("/verify", response_model=Token)
def verify_email(payload: TokenIn, request: Request, db: Session = Depends(get_db)):
    """Spend the link, switch the account on, and sign the student straight in."""
    _student_host(request)
    invite = resolve_invite(db, payload.token)
    if invite is None or invite.purpose != InvitePurpose.VERIFY.value:
        raise _BAD_LINK
    user = db.get(User, invite.user_id)
    if user is None or not is_independent_student(user):
        raise _BAD_LINK
    now = datetime.utcnow()
    user.is_active = True
    user.email_verified_at = user.email_verified_at or now
    invite.used_at = now
    db.commit()
    db.refresh(user)
    return Token(access_token=create_access_token(subject=user.id, college_id=None),
                 user=UserOut.model_validate(user))


class EmailIn(BaseModel):
    email: EmailStr


@router.post("/resend", status_code=202)
def resend_verification(payload: EmailIn, request: Request, db: Session = Depends(get_db)):
    _student_host(request)
    user = _find(db, payload.email)
    if user is not None and is_independent_student(user) and user.email_verified_at is None:
        _send_verification(db, user)
        db.commit()
    return ACCEPTED


@router.post("/forgot", status_code=202)
def forgot_password(payload: EmailIn, request: Request, db: Session = Depends(get_db)):
    """A reset link, for a confirmed independent student. College students reset
    through their college, which can see who they are."""
    _student_host(request)
    user = _find(db, payload.email)
    if (user is not None and is_independent_student(user) and user.is_active
            and user.email_verified_at is not None and not _recently_sent(db, user, InvitePurpose.RESET)):
        issued = issue_and_deliver(db, user, purpose=InvitePurpose.RESET)
        if issued.email_status == notifications.SKIPPED:
            logger.warning("Email not sent (no provider, or a placeholder address); reset link for %s: %s", user.email, issued.url)
        db.commit()
    return ACCEPTED
