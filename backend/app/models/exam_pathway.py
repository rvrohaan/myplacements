"""Competitive examination pathways: GATE, CAT, GRE, UPSC and the rest.

One row per exam, platform-wide and curated by the platform owner. It starts
from a short catalogue of stable facts (``services.exam_pathways.CATALOGUE``):
what the exam leads to, who it is for, its broad pattern, when it is usually
held, the conducting body's official site and free official resources. The
current cycle (this year's dates, this year's site - GATE's moves to a
different IIT every year) is kept separately, with the official page it came
from and when it was checked, because it goes out of date.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base

CATEGORIES = ("postgraduate", "government", "banking", "study_abroad", "law", "professional", "research")
STATUSES = ("published", "hidden")


class ExamPathway(Base):
    __tablename__ = "exam_pathways"

    id = Column(Integer, primary_key=True, index=True)
    #: Stable identifier, e.g. "gate", "cat".
    slug = Column(String(40), nullable=False, unique=True)
    name = Column(String(80), nullable=False)
    full_name = Column(String(200), nullable=True)
    conducting_body = Column(String(200), nullable=True)
    category = Column(String(24), nullable=False, default="postgraduate")
    #: What passing it leads to.
    leads_to = Column(Text, nullable=True)
    #: Who it suits, in plain words, and the discipline tags it matches
    #: (``models.competition.DISCIPLINES``).
    who_for = Column(Text, nullable=True)
    disciplines = Column(JSON, nullable=True)
    #: The broad pattern - sections, stages - which changes rarely.
    pattern = Column(Text, nullable=True)
    #: When it is usually held, in words ("Usually in February").
    usual_timing = Column(String(300), nullable=True)
    official_url = Column(String(500), nullable=True)
    #: [{"label", "url", "note"}] - free, official or widely used public resources.
    resources = Column(JSON, nullable=True)

    #: This year's cycle, kept apart because it goes stale.
    cycle_label = Column(String(80), nullable=True)
    cycle_dates = Column(Text, nullable=True)
    cycle_registration = Column(Text, nullable=True)
    cycle_url = Column(String(500), nullable=True)
    cycle_checked_on = Column(Date, nullable=True)

    status = Column(String(16), nullable=False, default="published")
    sort_order = Column(Integer, nullable=False, default=100)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class ExamFollow(Base):
    """A student preparing for an exam."""

    __tablename__ = "exam_follows"
    __table_args__ = (UniqueConstraint("student_id", "exam_id", name="uq_exam_follow"),)

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    exam_id = Column(Integer, ForeignKey("exam_pathways.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
