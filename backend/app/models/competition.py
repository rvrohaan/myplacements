"""Competition discovery: hackathons, coding contests, case competitions and the
like, open to college students in India, each with its official registration
link.

Platform-wide like the opportunity scan (``models.job_lead``): a hackathon is
the same fact for every college, so a weekly web scan finds it once and every
student sees it, matched to their own discipline and skills at read time. The
scan costs real credit and ships switched off
(``PlatformSetting.competition_scan_schedule_enabled``). The platform owner can
also add, edit and hide competitions by hand.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base

KINDS = ("hackathon", "coding_contest", "case_competition", "ideathon", "quiz", "design", "olympiad",
         "research", "other")
MODES = ("online", "offline", "hybrid")
#: Who a competition is for. "any" is open to every discipline.
DISCIPLINES = ("any", "engineering", "computer_science", "management", "commerce", "science", "design",
               "law", "medicine_pharmacy", "arts")
STATUSES = ("published", "hidden")
#: A student's own mark on a competition.
INTEREST = ("saved", "registered", "done")


class CompetitionScan(Base):
    """One weekly run; ``week`` is unique for scheduled runs, which makes the
    row a lock against an hourly cron."""

    __tablename__ = "competition_scans"

    id = Column(Integer, primary_key=True)
    week = Column(Date, nullable=False, index=True)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(16), nullable=False, default="ok")
    error = Column(Text, nullable=True)
    triggered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    found = Column(Integer, nullable=True)
    new_count = Column(Integer, nullable=True)


class Competition(Base):
    __tablename__ = "competitions"

    id = Column(Integer, primary_key=True, index=True)
    #: Normalised title + organiser: the same contest found twice is one row.
    dedupe_key = Column(String(400), nullable=False, unique=True)
    title = Column(String(200), nullable=False)
    organiser = Column(String(160), nullable=True)
    kind = Column(String(24), nullable=False, default="other")
    mode = Column(String(16), nullable=True)
    location = Column(String(160), nullable=True)
    #: Who may enter, in the organiser's terms ("2nd-4th year B.Tech, teams of 2-4").
    eligibility = Column(Text, nullable=True)
    disciplines = Column(JSON, nullable=True)
    skills = Column(JSON, nullable=True)
    summary = Column(Text, nullable=True)
    prizes = Column(String(300), nullable=True)
    team_size = Column(String(60), nullable=True)
    fee = Column(String(60), nullable=True)
    registration_url = Column(String(500), nullable=False)
    registration_deadline = Column(Date, nullable=True, index=True)
    starts_on = Column(Date, nullable=True)
    ends_on = Column(Date, nullable=True)
    status = Column(String(16), nullable=False, default="published", index=True)
    #: "scan" or "admin".
    source = Column(String(16), nullable=False, default="admin")
    scan_id = Column(Integer, ForeignKey("competition_scans.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class CompetitionInterest(Base):
    """A student's mark: saved, registered, or took part."""

    __tablename__ = "competition_interests"
    __table_args__ = (UniqueConstraint("student_id", "competition_id", name="uq_competition_interest"),)

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    competition_id = Column(Integer, ForeignKey("competitions.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(16), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

