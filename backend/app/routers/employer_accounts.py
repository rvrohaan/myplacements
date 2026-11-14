"""Sign-up for employers' HR on the open recruiter portal (recruiters.myplacements.in).

The same shape as the student sign-up (``routers.student_accounts``): an
account works only once its email is confirmed by link, and no response ever
says whether an address is registered. Two additions:

* **A work email.** The address's domain is the company: everyone signing up
  with ``@acme.com`` joins Acme's account, and a personal mailbox (Gmail and
  the like) proves nothing about who someone works for, so it is refused.
* **The company is approved by hand.** A confirmed account can sign in, but it
  sees no students until the platform owner has approved its company
  (``routers.talent``). Student data does not go to whoever fills in a form.
"""

import logging
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.links import recruiter_url
from app.core.security import create_access_token, get_password_hash
from app.core.tenant import is_recruiter_host
from app.models.hiring import Employer, HiringOrg, PENDING
from app.models.invite import InvitePurpose
from app.models.user import User, UserRole
from app.routers.student_accounts import ACCEPTED, EmailIn, TokenIn, _find, _recently_sent, _send_verification
from app.schemas.user import Token, UserOut
from app.services import notifications
from app.services.invites import is_employer, issue_and_deliver, resolve_invite

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/employer", tags=["employer-accounts"])

_BAD_LINK = HTTPException(status_code=400,
                          detail="This link is invalid or has expired. Sign in, or ask for a new link.")

#: Mailboxes anyone can open. Not exhaustive - approval is the real check -
#: but it turns away the obvious, and keeps one company from being "gmail.com".
FREE_MAIL_DOMAINS = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.in", "ymail.com", "rocketmail.com",
    "outlook.com", "hotmail.com", "live.com", "msn.com", "icloud.com", "me.com", "mac.com", "aol.com",
    "protonmail.com", "proton.me", "pm.me", "rediffmail.com", "zoho.com", "zohomail.in", "gmx.com",
    "gmx.net", "mail.com", "yandex.com", "yandex.ru", "tutanota.com", "fastmail.com", "hey.com",
})


def email_domain(email: str) -> str:
    return email.strip().lower().rsplit("@", 1)[-1]


def _recruiter_host(request: Request) -> None:
    if not is_recruiter_host(request):
        raise HTTPException(status_code=404, detail="Not found")


class EmployerSignupIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    company_name: str = Field(min_length=2, max_length=160)
    job_title: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=300)


@router.post("/signup", status_code=202)
def signup(payload: EmployerSignupIn, request: Request, db: Session = Depends(get_db)):
    _recruiter_host(request)
    domain = email_domain(payload.email)
    if domain in FREE_MAIL_DOMAINS:
        # Says nothing about any account: it is a rule about the address.
        raise HTTPException(status_code=422, detail="Use your work email - the one at your company's domain.")

    existing = _find(db, payload.email)
    if existing is not None:
        if is_employer(existing) and existing.email_verified_at is None:
            _send_verification(db, existing, link=recruiter_url)
            db.commit()
        return ACCEPTED

    org = db.query(HiringOrg).filter(HiringOrg.email_domain == domain).first()
    if org is None:
        # The first person from a company names it; the owner can correct it
        # when approving.
        org = HiringOrg(name=" ".join(payload.company_name.split()), email_domain=domain,
                        website=(payload.website or "").strip() or None, status=PENDING)
        db.add(org)
        db.flush()

    user = User(
        email=payload.email.strip().lower(), full_name=" ".join(payload.full_name.split()),
        hashed_password=get_password_hash(payload.password), role=UserRole.EMPLOYER,
        college_id=None, is_active=False,
    )
    db.add(user)
    db.flush()
    db.add(Employer(user_id=user.id, org_id=org.id, job_title=(payload.job_title or "").strip() or None))
    _send_verification(db, user, link=recruiter_url)
    db.commit()
    return ACCEPTED


@router.post("/verify", response_model=Token)
def verify_email(payload: TokenIn, request: Request, db: Session = Depends(get_db)):
    _recruiter_host(request)
    invite = resolve_invite(db, payload.token)
    if invite is None or invite.purpose != InvitePurpose.VERIFY.value:
        raise _BAD_LINK
    user = db.get(User, invite.user_id)
    if user is None or not is_employer(user):
        raise _BAD_LINK
    now = datetime.utcnow()
    user.is_active = True
    user.email_verified_at = user.email_verified_at or now
    invite.used_at = now
    db.commit()
    db.refresh(user)
    return Token(access_token=create_access_token(subject=user.id, college_id=None),
                 user=UserOut.model_validate(user))


@router.post("/resend", status_code=202)
def resend_verification(payload: EmailIn, request: Request, db: Session = Depends(get_db)):
    _recruiter_host(request)
    user = _find(db, payload.email)
    if user is not None and is_employer(user) and user.email_verified_at is None:
        _send_verification(db, user, link=recruiter_url)
        db.commit()
    return ACCEPTED


@router.post("/forgot", status_code=202)
def forgot_password(payload: EmailIn, request: Request, db: Session = Depends(get_db)):
    _recruiter_host(request)
    user = _find(db, payload.email)
    if (user is not None and is_employer(user) and user.is_active and user.email_verified_at is not None
            and not _recently_sent(db, user, InvitePurpose.RESET)):
        issued = issue_and_deliver(db, user, purpose=InvitePurpose.RESET)
        if issued.email_status == notifications.SKIPPED:
            logger.warning("Email not sent (no provider, or a placeholder address); reset link for %s: %s",
                           user.email, issued.url)
        db.commit()
    return ACCEPTED
