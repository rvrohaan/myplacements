"""TechRadar: what the colleges' employers are building, from their own words.

A weekly web scan reads the official engineering blogs and newsrooms of the
companies the platform's colleges actually work with, and keeps, per item, a
link, a summary in our own words, the concepts and student-learnable skills it
implies, and a project a student could build to show them. Never the article
itself: the source stays the employer's.

Like the opportunity scan (``models.job_lead``) it is platform-wide: Infosys's
engineering blog says the same thing to every college, so it is read once and
matched to each college's ``Company`` row by normalised name
(``company_key``). It costs real credit, so it ships switched off
(``PlatformSetting.tech_radar_schedule_enabled``).
"""

from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, Date, DateTime, ForeignKey, Integer, String, Text

from app.core.database import Base


class TechRadarScan(Base):
    """One weekly run. ``week`` (that week's Monday) is unique for scheduled
    runs, which makes the row a lock: an hourly cron finds it and does nothing."""

    __tablename__ = "tech_radar_scans"

    id = Column(Integer, primary_key=True, index=True)
    week = Column(Date, nullable=False, index=True)
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    status = Column(String(16), nullable=False, default="ok")
    error = Column(Text, nullable=True)
    #: Null for the scheduler; set when someone pressed "Scan now".
    triggered_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    companies = Column(Integer, nullable=True)
    found = Column(Integer, nullable=True)
    new_count = Column(Integer, nullable=True)


class TechRadarCompany(Base):
    """An employer the radar follows, platform-wide, and when it last looked -
    which is what rotates a capped weekly scan through every company in turn."""

    __tablename__ = "tech_radar_companies"

    id = Column(Integer, primary_key=True, index=True)
    company_key = Column(String(200), nullable=False, unique=True, index=True)
    company_name = Column(String(200), nullable=False)
    last_scanned_at = Column(DateTime, nullable=True)
    last_error = Column(Text, nullable=True)


class TechDevelopment(Base):
    __tablename__ = "tech_developments"

    id = Column(Integer, primary_key=True, index=True)
    company_key = Column(String(200), nullable=False, index=True)
    company_name = Column(String(200), nullable=False)
    #: company_key + the source URL: the same post found twice is one row.
    dedupe_key = Column(String(800), nullable=False, unique=True)
    scan_id = Column(Integer, ForeignKey("tech_radar_scans.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(300), nullable=False)
    #: Our summary, never the source's text.
    summary = Column(Text, nullable=True)
    source_url = Column(String(500), nullable=False)
    source_name = Column(String(160), nullable=True)
    #: "engineering_blog", "newsroom", "docs", "open_source", "careers".
    source_type = Column(String(32), nullable=True)
    published_on = Column(Date, nullable=True)
    retrieved_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    concepts = Column(JSON, nullable=True)
    #: Skills a student could learn to speak to this - what links it to the
    #: competency framework and to a student's gaps.
    skills = Column(JSON, nullable=True)
    #: "research", "pilot", "production", "announced".
    maturity = Column(String(16), nullable=True)
    suggested_project = Column(Text, nullable=True)
    #: Hidden from students when a member of staff marks it wrong or irrelevant.
    hidden = Column(Boolean, nullable=False, default=False)
