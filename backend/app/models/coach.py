"""The student placement coach: practice evidence, preparation plans, prep kits.

Three tables, each answering one of the questions the portal puts to a student:

* ``PracticeAttempt`` - "how did I do?" One scored mock exam or one evaluated
  mock-interview answer. These are the evidence the role readiness score reads
  for aptitude, communication and interview performance; without them those
  components are reported as *not yet assessed* rather than guessed.
* ``PrepPlan`` - "what should I do today?" A day-by-day plan (a 30-day roadmap
  toward a target role, or a 7-day recovery plan after a rejection) with the
  student's own tick-offs. The daily coach is just today's slice of the active
  plan.
* ``PrepKit`` - "am I ready for this company?" The AI-written part of a drive's
  preparation kit. Shared by every student preparing for the same drive, so a
  busy drive costs one generation, not one per applicant; the personal parts
  (eligibility, readiness) are computed live per student and never stored here.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base

#: PracticeAttempt.kind values. Plain strings, as in student_skills: a native
#: enum needs an autocommit migration for every value added later (GD, case).
EXAM = "exam"
INTERVIEW = "interview"
GD = "gd"  # an evaluated group-discussion practice
ATTEMPT_KINDS = (EXAM, INTERVIEW, GD)

#: PrepPlan.kind values.
ROADMAP = "roadmap"
RECOVERY = "recovery"


class PracticeAttempt(Base):
    __tablename__ = "practice_attempts"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=True)
    kind = Column(String(32), nullable=False)
    job_role = Column(String, nullable=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True)
    #: 0-100. For an exam, percent correct; for an interview answer, the
    #: evaluator's overall mark.
    score = Column(Float, nullable=False)
    #: Exam: {"by_category": {"Quantitative Aptitude": [correct, total], ...}}.
    #: Interview: {"question", "scores": {...}, "strengths", "improvements"}.
    detail = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    student = relationship("Student")


class PrepPlan(Base):
    __tablename__ = "prep_plans"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind = Column(String(32), nullable=False, default=ROADMAP)
    target_role = Column(String, nullable=True)
    #: Set on a recovery plan: the application it is recovering from.
    participant_id = Column(Integer, ForeignKey("drive_participants.id"), nullable=True)
    title = Column(String, nullable=False)
    summary = Column(Text, nullable=True)
    #: [{"day": 1, "focus": str, "tasks": [{"id", "area", "title", "detail", "minutes"}]}]
    days = Column(JSON, nullable=False)
    #: Recovery plans also carry the diagnosis:
    #: {"probable_reasons": [...], "competencies": [...], "resources": [...]}
    extra = Column(JSON, nullable=True)
    #: {task_id: "YYYY-MM-DD"} - what the student ticked off, and on which
    #: (local) day, which is what the streak is counted from.
    completed = Column(JSON, nullable=False, default=dict)
    start_date = Column(Date, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PrepKit(Base):
    __tablename__ = "prep_kits"

    id = Column(Integer, primary_key=True, index=True)
    drive_id = Column(
        Integer, ForeignKey("drives.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    #: {"company_profile", "role_profile", "stages", "interview_patterns",
    #:  "technical_topics", "aptitude_areas", "hr_questions", "final_three_days"}
    content = Column(JSON, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class CoachUsage(Base):
    """Billed calls per student per day, by kind. Caps on the expensive calls
    that leave nothing else behind to count - a GD turn writes no row of its
    own, so without this it could be called without limit."""

    __tablename__ = "coach_usage"
    __table_args__ = (UniqueConstraint("student_id", "day", "kind", name="uq_coach_usage"),)

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(Date, nullable=False)
    kind = Column(String(32), nullable=False)
    count = Column(Integer, nullable=False, default=0)
