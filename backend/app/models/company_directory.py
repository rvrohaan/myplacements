"""The national company directory: one public profile per employer.

A college's ``Company`` row is that college's working record - its MoU, the
packages it was offered, its officer's notes. None of that is for another
college's students. What *is* the same for everyone is the public face of the
employer: what it does, where it is, and where it publishes its jobs and its
engineering. That lives here, once per employer, keyed by the same normalised
name the TechRadar uses (``services.tech_radar.company_key``), so a profile
picks up the radar's findings and the opportunity scan's openings for free.

Profiles are curated by the platform owner. One can be drafted from what the
colleges already recorded (public fields only) or from the company's own
website with AI, but only a ``published`` profile reaches students: a
directory that tells a student where to apply has to be right.
"""

from datetime import datetime

from sqlalchemy import JSON, Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base

#: draft - not shown to students yet; published - shown; hidden - kept (so a
#: re-import does not bring it back as a fresh draft) but never shown.
PROFILE_STATUSES = ("draft", "published", "hidden")

#: Where the profile's text came from first. Informational.
PROFILE_SOURCES = ("colleges", "ai", "admin")


class CompanyProfile(Base):
    __tablename__ = "company_profiles"

    id = Column(Integer, primary_key=True, index=True)
    company_key = Column(String(200), nullable=False, unique=True, index=True)
    name = Column(String(200), nullable=False)
    sector = Column(String(120), nullable=True)
    #: A sentence or two in our own words.
    about = Column(Text, nullable=True)
    products_services = Column(Text, nullable=True)
    headquarters = Column(String(160), nullable=True)
    #: Indian offices / hiring locations, comma-separated.
    locations = Column(Text, nullable=True)
    size = Column(String(60), nullable=True)
    tech_stack = Column(Text, nullable=True)
    website = Column(String(500), nullable=True)
    careers_url = Column(String(500), nullable=True)
    engineering_blog_url = Column(String(500), nullable=True)
    #: Official ways to apply beyond the careers page, curated:
    #: [{"kind", "label", "url" | "email", "note"}] - see
    #: ``services.company_directory.CHANNEL_KINDS``. Public channels only;
    #: never a person's contact, which is a college's (``HRContact``).
    recruitment_channels = Column(JSON, nullable=True)
    status = Column(String(16), nullable=False, default="draft", index=True)
    source = Column(String(16), nullable=False, default="admin")
    #: Pages an AI draft was written from, so the owner can check them.
    sources = Column(JSON, nullable=True)
    ai_drafted_at = Column(DateTime, nullable=True)
    updated_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)


class DirectoryUnlock(Base):
    """A company profile a student opened in a given month. The plan allowance
    is the number of *different* companies a month (``services.entitlements``,
    feature ``company_profile``), so reopening one already opened this month
    is free; this row is what makes that possible."""

    __tablename__ = "directory_unlocks"
    __table_args__ = (UniqueConstraint("student_id", "profile_id", "month", name="uq_directory_unlock"),)

    id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id = Column(Integer, ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False)
    #: The first of the month it counts against.
    month = Column(Date, nullable=False)
    opened_at = Column(DateTime, nullable=False, default=datetime.utcnow)
