"""The resume builder: a student's own resume, kept up to date semester by semester.

The resume is *living*: projects, internships, certifications and the rest are
not copied into it but read from ``achievements`` every time it is shown, so
what a student adds in their third semester is on it the moment it exists.
What the draft stores is only what the student writes for the resume itself -
summary, contact lines, education, skill groups, extra sections - and which
achievements to leave off.

A ``ResumeSnapshot`` freezes the whole resume as it stood (typically once a
semester), so a student can see how it grew and download an earlier one.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text

from app.core.database import Base


class ResumeDraft(Base):
    __tablename__ = "resume_drafts"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, unique=True)
    #: See ``services.resume_builder.defaults`` for the shape.
    content = Column(JSON, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class ResumeSnapshot(Base):
    __tablename__ = "resume_snapshots"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    #: The student's semester when it was saved, if known.
    semester = Column(Integer, nullable=True)
    label = Column(String(80), nullable=False)
    #: The assembled resume (``services.resume_builder.assemble``), frozen.
    data = Column(JSON, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class RoleResume(Base):
    """A copy of the resume tailored to one role (and perhaps one employer) by
    the AI - Premium. Same content shape as the draft, so the same editor,
    preview and PDF work on it; the student can keep editing it."""

    __tablename__ = "role_resumes"

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(80), nullable=False)
    company = Column(String(120), nullable=True)
    job_description = Column(Text, nullable=True)
    content = Column(JSON, nullable=False)
    #: {"changes": [...], "gaps": [...]} - what the tailoring did, and what the
    #: role asks for that the student has not shown (never put on the resume).
    notes = Column(JSON, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
