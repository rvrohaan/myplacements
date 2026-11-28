"""A college's curriculum: its courses, semester by semester, for each
programme (and optionally branch), each tagged with the competency areas it
builds - problem solving, critical thinking, creativity, theory, programming,
labs. It is what the student's semester-wise roadmap is drawn from
(``services.roadmap``).
"""

from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String

from app.core.database import Base

#: The six areas the roadmap maps courses to.
AREAS = ("problem_solving", "critical_thinking", "creativity", "theory", "programming", "lab")


class CurriculumCourse(Base):
    __tablename__ = "curriculum_courses"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id", ondelete="CASCADE"), nullable=False, index=True)
    #: As students' ``programme`` is written ("B.Tech", "MBA").
    programme = Column(String(80), nullable=False)
    #: Empty for courses common to every branch of the programme.
    branch = Column(String(120), nullable=False, default="")
    semester = Column(Integer, nullable=False)
    code = Column(String(30), nullable=True)
    name = Column(String(200), nullable=False)
    credits = Column(Float, nullable=True)
    #: Subset of ``AREAS``.
    areas = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class StudentCourse(Base):
    """A course a student entered themselves: their whole curriculum when their
    college has not entered one (or they have no college), or an elective or
    extra course on top of the college's. Areas as on ``CurriculumCourse``."""

    __tablename__ = "student_courses"

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    semester = Column(Integer, nullable=False)
    code = Column(String(30), nullable=True)
    name = Column(String(200), nullable=False)
    credits = Column(Float, nullable=True)
    areas = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
