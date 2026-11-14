"""Alumni and industry mentoring - three audiences, three routers.

* ``/mentoring``        staff: the mentor roster. Leadership adds, invites, edits
                        and approves mentors, and moderates the Q&A groups;
                        anyone on staff can read the roster.
* ``/portal/mentoring`` students: the directory (ranked for them), 15-minute
                        session requests, the role-based Q&A groups, and - for
                        placed students - volunteering as a peer mentor.
* ``/mentor``           mentors, whatever account they hold (an alumnus's
                        ``mentor`` account, a senior's student account, a
                        faculty member's staff account): their own inbox only.

Every query is pinned to the caller's college, and a mentor reaches a session
only through ``Mentor.user_id == caller``, never an id they could swap.
"""

import re
import secrets
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_college_student, get_current_staff, get_current_student, get_current_user, require_roles
from app.core.links import tenant_url
from app.core.roles import LEADERSHIP_ROLES, STAFF_ROLES
from app.core.security import get_password_hash
from app.core.timeutil import to_local, to_naive_utc
from app.models.college import College
from app.models.mentoring import (
    ACTIVE, ALUMNI, CANCELLED, COMPLETED, DECLINED, FACULTY, INDUSTRY, NO_SHOW, OPEN_SESSION_STATUSES,
    PAUSED, PENDING, REQUESTED, SCHEDULED, SENIOR, SESSION_DECLINED, SESSION_TOPICS, Mentor, MentorAnswer,
    MentorQuestion, MentorSession,
)
from app.models.offer import Offer
from app.models.student import PlacementStatus, Student
from app.models.user import User, UserRole
from app.schemas.user import InviteOut
from app.services import mentoring, notifications
from app.services.invites import issue_and_deliver

staff_router = APIRouter(prefix="/mentoring", tags=["mentoring"], dependencies=[Depends(get_current_staff)])
# Mentors are the college's own alumni and contacts, so an independent student
# has no pool to draw on: every portal mentoring route needs a college.
portal_router = APIRouter(prefix="/portal/mentoring", tags=["mentoring"],
                          dependencies=[Depends(get_college_student)])
mentor_router = APIRouter(prefix="/mentor", tags=["mentoring"])

MAX_OPEN_REQUESTS = 3
MAX_QUESTIONS_PER_DAY = 5


# ---------------------------------------------------------------------------
# Shared
# ---------------------------------------------------------------------------


class ProfileFields(BaseModel):
    company: Optional[str] = Field(default=None, max_length=120)
    designation: Optional[str] = Field(default=None, max_length=120)
    graduation_year: Optional[int] = Field(default=None, ge=1950, le=2100)
    branch: Optional[str] = Field(default=None, max_length=60)
    expertise: Optional[str] = Field(default=None, max_length=500)
    groups: Optional[list[str]] = Field(default=None, max_length=6)
    bio: Optional[str] = Field(default=None, max_length=1500)
    linkedin_url: Optional[str] = Field(default=None, max_length=300)
    availability: Optional[str] = Field(default=None, max_length=200)
    weekly_capacity: Optional[int] = Field(default=None, ge=0, le=20)


def _apply_profile(mentor: Mentor, data: dict) -> None:
    for field, value in data.items():
        if field == "groups" and value is not None:
            value = [g for g in dict.fromkeys(value) if g in mentoring.GROUPS]
        elif isinstance(value, str):
            value = value.strip() or None
        if field == "linkedin_url" and value and not re.match(r"^https?://", value):
            raise HTTPException(status_code=400, detail="LinkedIn URL must start with https://")
        setattr(mentor, field, value)


def _when(naive_utc: datetime) -> str:
    """A session time for an email, on the college's clock."""
    return to_local(naive_utc).strftime("%d %b, %I:%M %p %Z")


def _since_midnight_utc() -> datetime:
    return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


def _question_out(q: MentorQuestion, *, viewer_student_id: Optional[int] = None, staff: bool = False) -> dict:
    asker = q.student.full_name if q.student else None
    return {
        "id": q.id,
        "group": q.role_group,
        "title": q.title,
        "body": q.body,
        # Anonymous to other students and to mentors; the placement cell always
        # knows who asked, so the groups stay moderated.
        "asked_by": asker if (staff or not q.anonymous) else "A student",
        "anonymous": q.anonymous,
        "mine": viewer_student_id is not None and q.student_id == viewer_student_id,
        "created_at": q.created_at,
        "answers": [
            {
                "id": a.id,
                "body": a.body,
                "created_at": a.created_at,
                "mentor": {
                    "id": a.mentor.id, "name": a.mentor.full_name, "kind": a.mentor.kind,
                    "company": a.mentor.company, "designation": a.mentor.designation,
                } if a.mentor else None,
            }
            for a in q.answers
        ],
    }


def _questions(db: Session, college_id: int, group: Optional[str], *, only_groups: Optional[list[str]] = None):
    q = db.query(MentorQuestion).filter(MentorQuestion.college_id == college_id)
    if group:
        q = q.filter(MentorQuestion.role_group == group)
    elif only_groups is not None:
        q = q.filter(MentorQuestion.role_group.in_(only_groups or ["-"]))
    return q.order_by(MentorQuestion.created_at.desc(), MentorQuestion.id.desc()).limit(100).all()


def _notify_by_email(db: Session, user: Optional[User], college_id: int, title: str, body: str, path: str) -> None:
    """Best effort: send_email already swallows provider trouble, and skips
    the synthetic addresses on student accounts."""
    if user is None or not user.is_active:
        return
    college = db.get(College, college_id)
    notifications.send_notification_email(
        to=user.email, name=user.full_name, college_name=college.name if college else None,
        title=title, body=body, url=tenant_url(college, path),
    )


# ---------------------------------------------------------------------------
# Staff: the roster
# ---------------------------------------------------------------------------


def _staff_mentor_out(db: Session, m: Mentor, stats: dict) -> dict:
    user = m.user
    return {
        **mentoring.public_profile(m, stats=stats.get(m.id)),
        "status": m.status,
        "weekly_capacity": m.weekly_capacity,
        "email": user.email if user and m.kind in (ALUMNI, INDUSTRY, FACULTY) else None,
        "account_role": user.role if user else None,
        # An invited outsider who has not set a password yet.
        "invite_pending": bool(user and user.role == UserRole.MENTOR and user.must_reset_password),
        "open_sessions": mentoring.load(db, m),
        "created_at": m.created_at,
    }


@staff_router.get("")
def list_mentors(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    mentors = (
        db.query(Mentor)
        .filter(Mentor.college_id == current_user.college_id)
        .order_by(Mentor.created_at.desc())
        .all()
    )
    stats = mentoring.ratings(db, [m.id for m in mentors])
    since = datetime.utcnow() - timedelta(days=30)
    sessions_30d = (
        db.query(MentorSession.status, func.count(MentorSession.id))
        .filter(MentorSession.college_id == current_user.college_id, MentorSession.created_at >= since)
        .group_by(MentorSession.status)
        .all()
    )
    unanswered = (
        db.query(func.count(MentorQuestion.id))
        .filter(MentorQuestion.college_id == current_user.college_id, ~MentorQuestion.answers.any())
        .scalar()
    )
    rated = [s["rating"] for s in stats.values() if s["rating"] is not None]
    return {
        "mentors": [_staff_mentor_out(db, m, stats) for m in mentors],
        "stats": {
            "active": sum(1 for m in mentors if m.status == ACTIVE),
            "pending": sum(1 for m in mentors if m.status == PENDING),
            "sessions_30d": dict(sessions_30d),
            "average_rating": round(sum(rated) / len(rated), 1) if rated else None,
            "unanswered_questions": unanswered or 0,
        },
        "groups": mentoring.GROUPS,
        "can_manage": current_user.role in LEADERSHIP_ROLES,
    }


class ExternalMentorIn(ProfileFields):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    kind: Literal["alumni", "industry"]


@staff_router.post("", status_code=201)
def add_external_mentor(
    payload: ExternalMentorIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*LEADERSHIP_ROLES)),
):
    """An alumnus or industry mentor: a ``mentor`` account with no usable
    password, plus a setup link, exactly like inviting a member of staff."""
    if current_user.college_id is None:
        raise HTTPException(status_code=400, detail="Add mentors from a college, not the console")
    email = payload.email.lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=400, detail="That email already has an account")
    user = User(
        email=email, full_name=payload.full_name.strip(), role=UserRole.MENTOR,
        hashed_password=get_password_hash(secrets.token_urlsafe(32)),
        college_id=current_user.college_id, must_reset_password=True,
    )
    db.add(user)
    db.flush()
    mentor = Mentor(college_id=current_user.college_id, user_id=user.id, kind=payload.kind,
                    status=ACTIVE, created_by_id=current_user.id, weekly_capacity=2)
    _apply_profile(mentor, payload.model_dump(exclude={"full_name", "email", "kind"}, exclude_unset=True))
    db.add(mentor)
    issued = issue_and_deliver(db, user, current_user)
    db.commit()
    db.refresh(mentor)
    return {"mentor": _staff_mentor_out(db, mentor, {}), "invite": InviteOut(**vars(issued))}


class FacultyMentorIn(ProfileFields):
    user_id: int


@staff_router.post("/faculty", status_code=201)
def add_faculty_mentor(
    payload: FacultyMentorIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*LEADERSHIP_ROLES)),
):
    user = db.get(User, payload.user_id)
    if not user or user.college_id != current_user.college_id or user.role not in STAFF_ROLES:
        raise HTTPException(status_code=404, detail="Staff member not found")
    if db.query(Mentor).filter(Mentor.user_id == user.id).first():
        raise HTTPException(status_code=400, detail="Already a mentor")
    mentor = Mentor(college_id=user.college_id, user_id=user.id, kind=FACULTY, status=ACTIVE,
                    created_by_id=current_user.id, weekly_capacity=2)
    _apply_profile(mentor, payload.model_dump(exclude={"user_id"}, exclude_unset=True))
    db.add(mentor)
    db.commit()
    db.refresh(mentor)
    return _staff_mentor_out(db, mentor, {})


def _college_mentor(db: Session, college_id: Optional[int], mentor_id: int) -> Mentor:
    m = db.query(Mentor).filter(Mentor.id == mentor_id, Mentor.college_id == college_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Mentor not found")
    return m


class MentorUpdate(ProfileFields):
    status: Optional[Literal["active", "paused", "declined"]] = None


@staff_router.put("/{mentor_id}")
def update_mentor(
    mentor_id: int,
    payload: MentorUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*LEADERSHIP_ROLES)),
):
    """Edit a profile, approve or decline a senior's volunteer request, or pause
    and reactivate. A paused or declined mentor drops out of the directory;
    their open requests stay on record."""
    m = _college_mentor(db, current_user.college_id, mentor_id)
    _apply_profile(m, payload.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(m)
    return _staff_mentor_out(db, m, mentoring.ratings(db, [m.id]))


@staff_router.post("/{mentor_id}/invite", response_model=InviteOut)
def resend_mentor_invite(
    mentor_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*LEADERSHIP_ROLES)),
):
    m = _college_mentor(db, current_user.college_id, mentor_id)
    if not m.user or m.user.role != UserRole.MENTOR:
        raise HTTPException(status_code=400, detail="Only external mentors sign in with an invite link")
    issued = issue_and_deliver(db, m.user, current_user)
    db.commit()
    return InviteOut(**vars(issued))


@staff_router.get("/questions")
def staff_questions(
    group: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return [_question_out(q, staff=True) for q in _questions(db, current_user.college_id, group)]


@staff_router.delete("/questions/{question_id}", status_code=204)
def remove_question(
    question_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*LEADERSHIP_ROLES)),
):
    q = db.query(MentorQuestion).filter(
        MentorQuestion.id == question_id, MentorQuestion.college_id == current_user.college_id
    ).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    db.delete(q)
    db.commit()


@staff_router.delete("/answers/{answer_id}", status_code=204)
def remove_answer(
    answer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*LEADERSHIP_ROLES)),
):
    a = (
        db.query(MentorAnswer)
        .join(MentorQuestion, MentorAnswer.question_id == MentorQuestion.id)
        .filter(MentorAnswer.id == answer_id, MentorQuestion.college_id == current_user.college_id)
        .first()
    )
    if not a:
        raise HTTPException(status_code=404, detail="Answer not found")
    db.delete(a)
    db.commit()


# ---------------------------------------------------------------------------
# Students
# ---------------------------------------------------------------------------


@portal_router.get("/mentors")
def mentor_directory(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    open_with = {
        mid for (mid,) in db.query(MentorSession.mentor_id).filter(
            MentorSession.student_id == student.id, MentorSession.status.in_(OPEN_SESSION_STATUSES)
        )
    }
    mentors = mentoring.directory(db, student)
    for m in mentors:
        m["requested"] = m["id"] in open_with
    return {
        "mentors": mentors,
        "topics": list(SESSION_TOPICS),
        "open_requests": len(open_with),
        "max_open_requests": MAX_OPEN_REQUESTS,
    }


class SessionRequest(BaseModel):
    mentor_id: int
    topic: str
    message: str = Field(min_length=20, max_length=1500)
    preferred_times: Optional[str] = Field(default=None, max_length=200)


@portal_router.post("/sessions", status_code=201)
def request_session(
    payload: SessionRequest,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    if payload.topic not in SESSION_TOPICS:
        raise HTTPException(status_code=400, detail="Pick a topic from the list")
    m = db.query(Mentor).filter(
        Mentor.id == payload.mentor_id, Mentor.college_id == student.college_id, Mentor.status == ACTIVE,
    ).first()
    if not m or m.user_id == student.user_id:
        raise HTTPException(status_code=404, detail="Mentor not found")
    mine = db.query(MentorSession).filter(
        MentorSession.student_id == student.id, MentorSession.status.in_(OPEN_SESSION_STATUSES)
    ).all()
    if any(s.mentor_id == m.id for s in mine):
        raise HTTPException(status_code=400, detail="You already have an open request with this mentor")
    if len(mine) >= MAX_OPEN_REQUESTS:
        raise HTTPException(
            status_code=400,
            detail=f"You can have {MAX_OPEN_REQUESTS} open requests at a time. Wait for one to be answered first.",
        )
    if mentoring.load(db, m) >= (m.weekly_capacity or 0):
        raise HTTPException(status_code=400, detail="This mentor is fully booked right now. Try again later or pick another mentor.")
    s = MentorSession(
        college_id=student.college_id, mentor_id=m.id, student_id=student.id, topic=payload.topic,
        message=payload.message.strip(),
        preferred_times=(payload.preferred_times or "").strip() or None,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    _notify_by_email(
        db, m.user, student.college_id,
        f"New mentoring request from {student.full_name}",
        f"{payload.topic}: {payload.message.strip()[:300]}",
        "/mentor",
    )
    return mentoring.session_out(s, for_mentor=False)


@portal_router.get("/sessions")
def my_sessions(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    rows = (
        db.query(MentorSession)
        .filter(MentorSession.student_id == student.id)
        .order_by(MentorSession.created_at.desc(), MentorSession.id.desc())
        .all()
    )
    return [mentoring.session_out(s, for_mentor=False) for s in rows]


def _student_session(db: Session, student: Student, session_id: int) -> MentorSession:
    s = db.query(MentorSession).filter(
        MentorSession.id == session_id, MentorSession.student_id == student.id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return s


@portal_router.post("/sessions/{session_id}/cancel")
def cancel_session(session_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    s = _student_session(db, student, session_id)
    if s.status not in OPEN_SESSION_STATUSES:
        raise HTTPException(status_code=400, detail="Only a pending or scheduled session can be cancelled")
    was_scheduled = s.status == SCHEDULED
    s.status = CANCELLED
    db.commit()
    if was_scheduled:
        _notify_by_email(db, s.mentor.user, s.college_id, f"{student.full_name} cancelled your session",
                         f"{s.topic}, {_when(s.scheduled_at)}", "/mentor")
    return mentoring.session_out(s, for_mentor=False)


class RatingIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    feedback: Optional[str] = Field(default=None, max_length=1000)


@portal_router.post("/sessions/{session_id}/rate")
def rate_session(
    session_id: int, payload: RatingIn,
    db: Session = Depends(get_db), student: Student = Depends(get_current_student),
):
    s = _student_session(db, student, session_id)
    if s.status != COMPLETED:
        raise HTTPException(status_code=400, detail="You can rate a session once it has happened")
    s.rating = payload.rating
    s.feedback = (payload.feedback or "").strip() or None
    db.commit()
    return mentoring.session_out(s, for_mentor=False)


@portal_router.get("/groups")
def groups(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    counts = dict(
        db.query(MentorQuestion.role_group, func.count(MentorQuestion.id))
        .filter(MentorQuestion.college_id == student.college_id)
        .group_by(MentorQuestion.role_group)
        .all()
    )
    mentors = db.query(Mentor).filter(Mentor.college_id == student.college_id, Mentor.status == ACTIVE).all()
    targets = {t["role"] for t in mentoring.targets_of(student)}
    return [
        {"group": g, "questions": counts.get(g, 0),
         "mentors": sum(1 for m in mentors if g in (m.groups or [])),
         "yours": g in targets}
        for g in mentoring.GROUPS
    ]


@portal_router.get("/questions")
def student_questions(
    group: Optional[str] = None,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    return [_question_out(q, viewer_student_id=student.id) for q in _questions(db, student.college_id, group)]


class QuestionIn(BaseModel):
    group: str
    title: str = Field(min_length=10, max_length=200)
    body: Optional[str] = Field(default=None, max_length=2000)
    anonymous: bool = False


@portal_router.post("/questions", status_code=201)
def ask_question(payload: QuestionIn, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    if payload.group not in mentoring.GROUPS:
        raise HTTPException(status_code=400, detail="Pick a group from the list")
    today = (
        db.query(func.count(MentorQuestion.id))
        .filter(MentorQuestion.student_id == student.id, MentorQuestion.created_at >= _since_midnight_utc())
        .scalar()
    )
    if (today or 0) >= MAX_QUESTIONS_PER_DAY:
        raise HTTPException(status_code=429, detail="That's enough questions for today. Come back tomorrow.")
    q = MentorQuestion(college_id=student.college_id, role_group=payload.group, student_id=student.id,
                       title=payload.title.strip(), body=(payload.body or "").strip() or None,
                       anonymous=payload.anonymous)
    db.add(q)
    db.commit()
    db.refresh(q)
    return _question_out(q, viewer_student_id=student.id)


@portal_router.delete("/questions/{question_id}", status_code=204)
def delete_my_question(question_id: int, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    q = db.query(MentorQuestion).filter(
        MentorQuestion.id == question_id, MentorQuestion.student_id == student.id
    ).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    db.delete(q)
    db.commit()


@portal_router.get("/volunteer")
def volunteer_status(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    m = db.query(Mentor).filter(Mentor.user_id == student.user_id).first()
    return {
        "eligible": student.placement_status == PlacementStatus.PLACED,
        "status": m.status if m else None,
        "groups": mentoring.GROUPS,
    }


@portal_router.post("/volunteer", status_code=201)
def volunteer(payload: ProfileFields, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """A placed student offers to mentor juniors. Staff approve before they
    appear in the directory."""
    if student.placement_status != PlacementStatus.PLACED:
        raise HTTPException(status_code=403, detail="Peer mentoring opens once you are placed")
    if db.query(Mentor).filter(Mentor.user_id == student.user_id).first():
        raise HTTPException(status_code=400, detail="You have already volunteered")
    offer = (
        db.query(Offer).filter(Offer.student_id == student.id).order_by(Offer.ctc.desc().nullslast()).first()
    )
    m = Mentor(college_id=student.college_id, user_id=student.user_id, kind=SENIOR, status=PENDING,
               branch=student.branch, graduation_year=student.batch_year, weekly_capacity=2,
               company=(offer.company.name if offer and offer.company else None),
               designation=offer.role if offer else None)
    _apply_profile(m, payload.model_dump(exclude_unset=True))
    db.add(m)
    db.commit()
    return {"eligible": True, "status": m.status, "groups": mentoring.GROUPS}


# ---------------------------------------------------------------------------
# Mentors
# ---------------------------------------------------------------------------


def get_current_mentor(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> Mentor:
    m = db.query(Mentor).filter(Mentor.user_id == user.id, Mentor.college_id == user.college_id).first()
    if not m or m.status not in (ACTIVE, PAUSED):
        raise HTTPException(status_code=403, detail="Mentor profile required")
    return m


def _mentor_me(db: Session, m: Mentor) -> dict:
    stats = mentoring.ratings(db, [m.id]).get(m.id, {})
    waiting = (
        db.query(func.count(MentorSession.id))
        .filter(MentorSession.mentor_id == m.id, MentorSession.status == REQUESTED)
        .scalar()
    )
    unanswered = (
        db.query(func.count(MentorQuestion.id))
        .filter(MentorQuestion.college_id == m.college_id,
                MentorQuestion.role_group.in_(m.groups or ["-"]),
                ~MentorQuestion.answers.any())
        .scalar()
    )
    return {
        **mentoring.public_profile(m, stats=stats),
        "status": m.status,
        "weekly_capacity": m.weekly_capacity,
        "email": m.user.email if m.user else None,
        "account_role": m.user.role if m.user else None,
        "waiting_requests": waiting or 0,
        "unanswered_in_my_groups": unanswered or 0,
        "all_groups": mentoring.GROUPS,
    }


@mentor_router.get("/me")
def mentor_me(db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    return _mentor_me(db, m)


class MentorSelfUpdate(ProfileFields):
    status: Optional[Literal["active", "paused"]] = None


@mentor_router.put("/me")
def update_mentor_me(payload: MentorSelfUpdate, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    _apply_profile(m, payload.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(m)
    return _mentor_me(db, m)


@mentor_router.get("/sessions")
def mentor_sessions(db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    rows = db.query(MentorSession).filter(MentorSession.mentor_id == m.id).all()
    order = {REQUESTED: 0, SCHEDULED: 1}
    rows.sort(key=lambda s: (order.get(s.status, 2), -(s.created_at.timestamp())))
    return [mentoring.session_out(s, for_mentor=True) for s in rows]


def _mentor_session(db: Session, m: Mentor, session_id: int) -> MentorSession:
    s = db.query(MentorSession).filter(MentorSession.id == session_id, MentorSession.mentor_id == m.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return s


class AcceptIn(BaseModel):
    scheduled_at: datetime
    meeting_link: str = Field(min_length=8, max_length=500)
    note: Optional[str] = Field(default=None, max_length=1000)
    duration_minutes: int = Field(default=15, ge=10, le=60)


@mentor_router.post("/sessions/{session_id}/accept")
def accept_session(session_id: int, payload: AcceptIn, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    s = _mentor_session(db, m, session_id)
    if s.status not in (REQUESTED, SCHEDULED):
        raise HTTPException(status_code=400, detail="This request is no longer open")
    when = to_naive_utc(payload.scheduled_at) if payload.scheduled_at.tzinfo else payload.scheduled_at
    now = datetime.utcnow()
    if when < now - timedelta(minutes=5) or when > now + timedelta(days=60):
        raise HTTPException(status_code=400, detail="Pick a time in the next 60 days")
    if not re.match(r"^https?://", payload.meeting_link.strip()):
        raise HTTPException(status_code=400, detail="Meeting link must start with https://")
    rescheduled = s.status == SCHEDULED
    s.status = SCHEDULED
    s.scheduled_at = when
    s.duration_minutes = payload.duration_minutes
    s.meeting_link = payload.meeting_link.strip()
    if payload.note is not None:
        s.mentor_note = payload.note.strip() or None
    db.commit()
    _notify_by_email(
        db, s.student.user if s.student else None, s.college_id,
        f"{m.full_name} {'moved' if rescheduled else 'accepted'} your mentoring session",
        f"{s.topic} on {_when(when)} ({s.duration_minutes} min).", "/portal/mentoring",
    )
    return mentoring.session_out(s, for_mentor=True)


class NoteIn(BaseModel):
    note: Optional[str] = Field(default=None, max_length=1000)


@mentor_router.post("/sessions/{session_id}/decline")
def decline_session(session_id: int, payload: NoteIn, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    s = _mentor_session(db, m, session_id)
    if s.status not in OPEN_SESSION_STATUSES:
        raise HTTPException(status_code=400, detail="This request is no longer open")
    s.status = SESSION_DECLINED
    s.mentor_note = (payload.note or "").strip() or None
    db.commit()
    return mentoring.session_out(s, for_mentor=True)


@mentor_router.post("/sessions/{session_id}/complete")
def complete_session(session_id: int, payload: NoteIn, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    s = _mentor_session(db, m, session_id)
    if s.status != SCHEDULED:
        raise HTTPException(status_code=400, detail="Only a scheduled session can be marked done")
    s.status = COMPLETED
    if payload.note:
        s.mentor_note = payload.note.strip()
    db.commit()
    return mentoring.session_out(s, for_mentor=True)


@mentor_router.post("/sessions/{session_id}/no-show")
def no_show(session_id: int, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    s = _mentor_session(db, m, session_id)
    if s.status != SCHEDULED:
        raise HTTPException(status_code=400, detail="Only a scheduled session can be marked as a no-show")
    s.status = NO_SHOW
    db.commit()
    return mentoring.session_out(s, for_mentor=True)


@mentor_router.get("/questions")
def mentor_questions(
    group: Optional[str] = None,
    scope: Literal["mine", "all"] = "mine",
    db: Session = Depends(get_db),
    m: Mentor = Depends(get_current_mentor),
):
    rows = _questions(db, m.college_id, group, only_groups=None if scope == "all" else (m.groups or []))
    out = [_question_out(q) for q in rows]
    for q in out:
        q["answered_by_me"] = any(a["mentor"] and a["mentor"]["id"] == m.id for a in q["answers"])
    return out


class AnswerIn(BaseModel):
    body: str = Field(min_length=10, max_length=3000)


@mentor_router.post("/questions/{question_id}/answers", status_code=201)
def answer_question(question_id: int, payload: AnswerIn, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    if m.status != ACTIVE:
        raise HTTPException(status_code=400, detail="Reactivate your profile to answer questions")
    q = db.query(MentorQuestion).filter(MentorQuestion.id == question_id, MentorQuestion.college_id == m.college_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Question not found")
    db.add(MentorAnswer(question_id=q.id, mentor_id=m.id, body=payload.body.strip()))
    db.commit()
    db.refresh(q)
    return _question_out(q)


@mentor_router.delete("/answers/{answer_id}", status_code=204)
def delete_my_answer(answer_id: int, db: Session = Depends(get_db), m: Mentor = Depends(get_current_mentor)):
    a = db.query(MentorAnswer).filter(MentorAnswer.id == answer_id, MentorAnswer.mentor_id == m.id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Answer not found")
    db.delete(a)
    db.commit()
