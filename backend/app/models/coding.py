"""A student's work on the coding problems (``services.coding``).

The code runs in the student's own browser, never on our server, so the
result is the browser's word: kept as practice for the student, labelled as
self-run, and never shown on the passport or to recruiters.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base


class CodingAttempt(Base):
    __tablename__ = "coding_attempts"
    __table_args__ = (UniqueConstraint("student_id", "problem_slug", "language", name="uq_coding_attempt"),)

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    problem_slug = Column(String(80), nullable=False)
    language = Column(String(16), nullable=False)
    code = Column(Text, nullable=False)
    passed = Column(Integer, nullable=False, default=0)
    total = Column(Integer, nullable=False, default=0)
    #: When every test first passed; stays set if a later edit breaks it.
    solved_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
