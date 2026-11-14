"""Employers on the open recruiter portal (recruiters.myplacements.in).

Distinct from ``models.recruiter``: those recruiters are invited by a college
for that college's drives. These come on their own, from any company, and see
only students who chose to be found.

A ``HiringOrg`` is the company, identified by its email domain - everyone who
signs up with ``@acme.com`` joins Acme's account. It is the unit the platform
owner approves, the unit a plan belongs to, and the unit that spends profile
views; one HR person opening a profile opens it for their colleagues too.
"""

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.core.database import Base

PENDING = "pending"
APPROVED = "approved"
REJECTED = "rejected"
SUSPENDED = "suspended"
ORG_STATUSES = (PENDING, APPROVED, REJECTED, SUSPENDED)


class HiringOrg(Base):
    __tablename__ = "hiring_orgs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    #: "acme.com" - lower case, no "@". The account's identity.
    email_domain = Column(String(120), nullable=False, unique=True, index=True)
    website = Column(String(300), nullable=True)
    status = Column(String(16), nullable=False, default=PENDING, index=True)
    #: Shown to the employer when rejected or suspended.
    review_note = Column(Text, nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Employer(Base):
    """One HR person's account, inside their company's."""

    __tablename__ = "employers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True)
    org_id = Column(Integer, ForeignKey("hiring_orgs.id", ondelete="CASCADE"), nullable=False, index=True)
    job_title = Column(String(120), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    user = relationship("User")
    org = relationship("HiringOrg")


class ProfileUnlock(Base):
    """A company opened a student's full profile. Once opened it stays open for
    that company; the plan meters new openings per calendar month (``month`` is
    its first day)."""

    __tablename__ = "profile_unlocks"
    __table_args__ = (UniqueConstraint("org_id", "student_id", name="uq_profile_unlock"),)

    id = Column(Integer, primary_key=True, index=True)
    org_id = Column(Integer, ForeignKey("hiring_orgs.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    #: Who opened it.
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    month = Column(Date, nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ShortlistEntry(Base):
    """A student a company is interested in, shared by its HR team."""

    __tablename__ = "talent_shortlist"
    __table_args__ = (UniqueConstraint("org_id", "student_id", name="uq_talent_shortlist"),)

    id = Column(Integer, primary_key=True, index=True)
    org_id = Column(Integer, ForeignKey("hiring_orgs.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    added_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
