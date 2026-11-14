"""A student's progress over time: where they stood, and what they must retest.

Readiness is computed live from the evidence, so on its own it only ever says
"now". Two tables give it a past and a next step:

* ``ReadinessSnapshot`` - one row per student, target role and day, written
  when readiness is computed for the student. Enough to draw "62 -> 71 over
  three weeks" without recomputing history from evidence that has since moved.
* ``Reassessment`` - the loop the coach closes. A weak exam section, or a
  rejection with a recovery plan, opens one with a baseline and a due date; the
  next marked paper of the same kind closes it with a result. The before/after
  pair is the "SQL 40% -> 78%" a student, an officer or a recruiter can trust,
  because both ends were marked by the server.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint

from app.core.database import Base

#: Reassessment.kind values.
EXAM_SECTION = "exam_section"  # one weak section of a mock exam
RECOVERY = "recovery"          # a company's paper, after a rejection there

#: Reassessment.status values.
OPEN = "open"
DONE = "done"


class ReadinessSnapshot(Base):
    __tablename__ = "readiness_snapshots"
    __table_args__ = (
        UniqueConstraint("student_id", "role", "day", name="uq_readiness_snapshot_day"),
    )

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role = Column(String(120), nullable=False)
    day = Column(Date, nullable=False)
    score = Column(Float, nullable=True)
    #: {component key: score or None} - None is "not assessed", kept distinct
    #: from 0 exactly as the live score keeps it.
    components = Column(JSON, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Reassessment(Base):
    __tablename__ = "reassessments"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=True)
    kind = Column(String(24), nullable=False)
    #: The exam section ("Logical Reasoning"), or "Overall" for a whole paper.
    topic = Column(String(120), nullable=False)
    #: What closes it: the next server-marked paper with this key.
    paper_key = Column(String(200), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True)
    job_role = Column(String(120), nullable=True)
    baseline = Column(Float, nullable=True)
    due_on = Column(Date, nullable=False)
    status = Column(String(16), nullable=False, default=OPEN, index=True)
    result = Column(Float, nullable=True)
    source_attempt_id = Column(Integer, ForeignKey("practice_attempts.id"), nullable=True)
    result_attempt_id = Column(Integer, ForeignKey("practice_attempts.id"), nullable=True)
    plan_id = Column(Integer, ForeignKey("prep_plans.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    completed_at = Column(DateTime, nullable=True)
