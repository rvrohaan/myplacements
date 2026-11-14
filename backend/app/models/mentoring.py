"""Alumni and industry mentoring.

Four kinds of mentor, one profile table:

* ``alumni`` / ``industry`` - outside people. They get a ``mentor`` user account,
  invited by the placement cell, and see only their mentoring inbox.
* ``senior``  - a recently placed student, who volunteers from the portal and is
  approved by staff. Keeps their student account.
* ``faculty`` - a career adviser among the staff. Keeps their staff account.

So a profile points at whichever user it belongs to, and the role on that user
decides which app they sign in to; the profile decides whether they mentor.

Students reach mentors two ways: a 15-minute session request (private, one
student and one mentor), and role-based Q&A groups (visible to the college's
students and mentors), where any mentor in the group can answer.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from app.core.database import Base

# Mentor.kind
ALUMNI = "alumni"
INDUSTRY = "industry"
SENIOR = "senior"
FACULTY = "faculty"
KINDS = (ALUMNI, INDUSTRY, SENIOR, FACULTY)

# Mentor.status
PENDING = "pending"      # a senior's volunteer request, awaiting staff approval
ACTIVE = "active"
PAUSED = "paused"        # the mentor is taking a break; hidden from the directory
DECLINED = "declined"
MENTOR_STATUSES = (PENDING, ACTIVE, PAUSED, DECLINED)

# MentorSession.status
REQUESTED = "requested"
SCHEDULED = "scheduled"
COMPLETED = "completed"
SESSION_DECLINED = "declined"
CANCELLED = "cancelled"
NO_SHOW = "no_show"
OPEN_SESSION_STATUSES = (REQUESTED, SCHEDULED)

SESSION_TOPICS = (
    "Career guidance",
    "Company insights",
    "Interview preparation",
    "Resume review",
    "Higher studies",
    "Other",
)


class Mentor(Base):
    __tablename__ = "mentors"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    kind = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default=ACTIVE)

    company = Column(String, nullable=True)
    designation = Column(String, nullable=True)
    graduation_year = Column(Integer, nullable=True)
    branch = Column(String, nullable=True)
    #: Free text, comma-separated: "System design, Java, Product management".
    expertise = Column(Text, nullable=True)
    #: Role groups they answer questions in: ["Software Developer", ...].
    groups = Column(JSON, nullable=True)
    bio = Column(Text, nullable=True)
    linkedin_url = Column(String, nullable=True)
    #: In their words: "Weekday evenings after 7, Saturday mornings".
    availability = Column(String, nullable=True)
    #: Sessions they will take in a week. Requests stop when it is reached.
    weekly_capacity = Column(Integer, nullable=False, default=2)

    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", foreign_keys=[user_id])

    @property
    def full_name(self) -> str | None:
        return self.user.full_name if self.user else None


class MentorSession(Base):
    __tablename__ = "mentor_sessions"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=False, index=True)
    mentor_id = Column(Integer, ForeignKey("mentors.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    topic = Column(String(64), nullable=False)
    message = Column(Text, nullable=False)
    preferred_times = Column(String, nullable=True)
    status = Column(String(32), nullable=False, default=REQUESTED)

    scheduled_at = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, nullable=False, default=15)
    meeting_link = Column(String, nullable=True)
    #: The mentor's note: a welcome on accepting, a reason on declining, or
    #: their follow-up after the session.
    mentor_note = Column(Text, nullable=True)

    rating = Column(Integer, nullable=True)  # 1-5, by the student, after completion
    feedback = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    mentor = relationship("Mentor")
    student = relationship("Student")


class MentorQuestion(Base):
    """A question asked in a role group. Visible to the college's students and
    mentors; the asker may stay anonymous to other students (never to staff)."""

    __tablename__ = "mentor_questions"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=False, index=True)
    role_group = Column(String(80), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    body = Column(Text, nullable=True)
    anonymous = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    student = relationship("Student")
    answers = relationship(
        "MentorAnswer", back_populates="question", cascade="all, delete-orphan",
        order_by="MentorAnswer.created_at",
    )


class MentorAnswer(Base):
    __tablename__ = "mentor_answers"

    id = Column(Integer, primary_key=True, index=True)
    question_id = Column(Integer, ForeignKey("mentor_questions.id", ondelete="CASCADE"), nullable=False, index=True)
    mentor_id = Column(Integer, ForeignKey("mentors.id", ondelete="CASCADE"), nullable=False)
    body = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    question = relationship("MentorQuestion", back_populates="answers")
    mentor = relationship("Mentor")
