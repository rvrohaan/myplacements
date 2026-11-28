"""The learning library: free resources students can browse
(``services.learning``).

Platform-wide, like the company directory: a good free SQL course is the same
for every college. The platform owner curates it; ``CATALOGUE`` in the service
is the starting set. ``skills`` is what links a resource to the competency
framework, so a student's missing skills pick their recommendations.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base

KINDS = ("course", "docs", "practice", "book", "video")
LEVELS = ("beginner", "intermediate", "advanced", "any")


class LearningResource(Base):
    __tablename__ = "learning_resources"

    id = Column(Integer, primary_key=True)
    #: Stable key; catalogue entries are matched on it.
    slug = Column(String(80), nullable=False, unique=True, index=True)
    title = Column(String(200), nullable=False)
    provider = Column(String(120), nullable=True)
    url = Column(String(500), nullable=False)
    kind = Column(String(16), nullable=False, default="course")
    level = Column(String(16), nullable=False, default="any")
    about = Column(Text, nullable=True)
    skills = Column(JSON, nullable=True)
    #: Rough hours to finish, when that makes sense (a course, a book).
    hours = Column(Integer, nullable=True)
    #: "free" or "free_certificate_paid" - the library only lists free learning.
    cost = Column(String(32), nullable=False, default="free")
    status = Column(String(16), nullable=False, default="published", index=True)
    sort_order = Column(Integer, nullable=False, default=100)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class LearningProgress(Base):
    """A student marking a resource as started or finished, for themselves."""

    __tablename__ = "learning_progress"
    __table_args__ = (UniqueConstraint("student_id", "resource_id", name="uq_learning_progress"),)

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    resource_id = Column(Integer, ForeignKey("learning_resources.id", ondelete="CASCADE"), nullable=False)
    #: "saved", "started" or "done".
    state = Column(String(16), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
