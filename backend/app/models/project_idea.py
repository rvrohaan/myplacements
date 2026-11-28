"""Project ideas the AI suggested to a student (``services.project_ideas``).

Two kinds, both on Premium and Gold only:

* ``industry`` - a project that shows an employer the skills a target role
  needs, grounded in what the student's target employers publish (TechRadar).
* ``research`` - a research or deep-tech question a student could investigate,
  with an approach and search terms for the literature. No citations: the
  model is told not to name papers, so it cannot invent one.

Ideas are the student's own; nothing here is shown to staff or recruiters.
A finished project goes on Achievements like any other.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text

from app.core.database import Base

INDUSTRY = "industry"
RESEARCH = "research"
KINDS = (INDUSTRY, RESEARCH)
STATUSES = ("idea", "saved", "started", "done")


class ProjectIdea(Base):
    __tablename__ = "project_ideas"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(16), nullable=False)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=True)
    #: Everything else the idea carries (problem, steps, deliverables, ...).
    details = Column(JSON, nullable=True)
    skills_used = Column(JSON, nullable=True)
    skills_new = Column(JSON, nullable=True)
    difficulty = Column(String(16), nullable=True)
    weeks = Column(Integer, nullable=True)
    #: What the student asked to focus on, if anything.
    focus = Column(String(300), nullable=True)
    status = Column(String(16), nullable=False, default="idea")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
