"""Recruiter access: an employer's own login to one college's placement data.

A recruiter account belongs to exactly one company at exactly one college, and
reaches nothing but that company's drives there. For each open drive it sees the
students the drive's own rules make eligible, and can shortlist them. The
placement cell invites recruiters (leadership for any company, an officer for
the companies allocated to them) and can switch an account off at any time.
"""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.database import Base


class Recruiter(Base):
    __tablename__ = "recruiters"

    id = Column(Integer, primary_key=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id"), nullable=False, index=True)
    company_id = Column(Integer, ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    designation = Column(String, nullable=True)
    #: The HR contact this login was made for, when it came from one.
    hr_contact_id = Column(Integer, ForeignKey("hr_contacts.id", ondelete="SET NULL"), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = Column(DateTime, nullable=True)

    user = relationship("User", foreign_keys=[user_id])
    company = relationship("Company")

    @property
    def full_name(self) -> str | None:
        return self.user.full_name if self.user else None
