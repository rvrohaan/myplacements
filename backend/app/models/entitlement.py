"""Who is on which plan, and since when.

A ``PlanGrant`` gives Premium or Gold either to one student or to every student
of a college. A student's plan is the best grant in force for them, either way;
with none, they are on Free. Grants are never deleted: revoking one stamps
``revoked_at``, so what a student was entitled to on any past day can still be
answered.

Grants are made by hand by the platform owner, or bought: a paid Cashfree
order (``models.payment``) is just another source of a personal grant - which
is also how a student with no college gets anything but Free.
"""

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, Text

from app.core.database import Base

FREE = "free"
PREMIUM = "premium"
GOLD = "gold"
PLANS = (FREE, PREMIUM, GOLD)
RANK = {FREE: 0, PREMIUM: 1, GOLD: 2}

#: Where a grant came from.
ADMIN = "admin"
CASHFREE = "cashfree"


class PlanGrant(Base):
    __tablename__ = "plan_grants"

    id = Column(Integer, primary_key=True, index=True)
    #: Exactly one of these is set.
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    college_id = Column(Integer, ForeignKey("colleges.id", ondelete="CASCADE"), nullable=True, index=True)
    #: An employer's company on the open recruiter portal (services.talent).
    org_id = Column(Integer, ForeignKey("hiring_orgs.id", ondelete="CASCADE"), nullable=True, index=True)
    plan = Column(String(16), nullable=False)
    starts_on = Column(Date, nullable=False)
    #: Inclusive. Null means until revoked.
    ends_on = Column(Date, nullable=True)
    source = Column(String(16), nullable=False, default=ADMIN)
    note = Column(Text, nullable=True)
    granted_by_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    revoked_at = Column(DateTime, nullable=True)
