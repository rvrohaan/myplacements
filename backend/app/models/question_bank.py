"""Mock-exam questions kept and reused, and the papers students sit from them.

Two problems with generating every paper on the spot and marking it in the
browser: the score was whatever the browser said it was, so it could never be
evidence; and every paper was a fresh AI call, though the same "TCS general
screening test" paper suits every student who asks for it.

* ``ExamQuestion`` - one MCQ in the bank. Platform-wide, like job postings:
  nothing in a question belongs to a college, so a paper one college's student
  paid for serves every tenant. ``paper_key`` is what a request is matched on
  (company + role, normalised). The answer never leaves the server until the
  student has committed to an option.
* ``ExamSession`` - one paper as a student sat it: which questions, in what
  order, what they chose. Answers are locked as they are given, and the finished
  session becomes a ``PracticeAttempt`` marked ``"marked": "server"`` - the
  only kind of exam score the passport will show.
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text

from app.core.database import Base


class ExamQuestion(Base):
    __tablename__ = "exam_questions"

    id = Column(Integer, primary_key=True, index=True)
    paper_key = Column(String(200), nullable=False, index=True)
    #: As shown: "TCS", "Software Engineer". Display only; matching uses paper_key.
    company_label = Column(String(200), nullable=True)
    job_role = Column(String(120), nullable=True)
    category = Column(String(80), nullable=False)
    question = Column(Text, nullable=False)
    options = Column(JSON, nullable=False)
    correct_index = Column(Integer, nullable=False)
    explanation = Column(Text, nullable=True)
    #: Lowercased, whitespace-collapsed question text - so a regeneration that
    #: repeats a question it already wrote does not add it twice.
    fingerprint = Column(String(64), nullable=False, index=True)

    #: How it does in the wild. A question almost nobody gets right, or almost
    #: everybody does, is a candidate to retire.
    served_count = Column(Integer, nullable=False, default=0)
    correct_count = Column(Integer, nullable=False, default=0)
    retired = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ExamSession(Base):
    __tablename__ = "exam_sessions"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(
        Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True
    )
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True)
    job_role = Column(String(120), nullable=True)
    paper_key = Column(String(200), nullable=False)
    #: ExamQuestion ids in the order shown.
    question_ids = Column(JSON, nullable=False)
    #: {"<position>": chosen option index}. Written once per position.
    answers = Column(JSON, nullable=False, default=dict)
    started_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    finished_at = Column(DateTime, nullable=True)
    attempt_id = Column(Integer, ForeignKey("practice_attempts.id"), nullable=True)
