"""Plan purchases through Cashfree.

One row per checkout a student starts, written in the same request that gets
Cashfree's payment session - so nobody can pay for an order we have no record
of - and at the price *we* set: the browser never says what to charge. A paid order becomes a personal ``PlanGrant`` exactly once; ``grant_id``
is what makes the browser's confirmation and Cashfree's webhook, which race
each other, safe to both arrive.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.core.database import Base

CREATED = "created"
PAID = "paid"


class PaymentOrder(Base):
    __tablename__ = "payment_orders"

    id = Column(Integer, primary_key=True, index=True)
    #: Our id, sent to Cashfree as its order_id.
    order_id = Column(String(45), nullable=False, unique=True, index=True)
    #: Who is buying: a student, or an employer's company. Exactly one is set.
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=True, index=True)
    org_id = Column(Integer, ForeignKey("hiring_orgs.id", ondelete="CASCADE"), nullable=True, index=True)
    plan = Column(String(16), nullable=False)
    #: "month" or "year".
    period = Column(String(8), nullable=False)
    amount_inr = Column(Integer, nullable=False)
    status = Column(String(16), nullable=False, default=CREATED)
    #: Cashfree's id for the successful payment, for refunds and support.
    cf_payment_id = Column(String(64), nullable=True)
    grant_id = Column(Integer, ForeignKey("plan_grants.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    paid_at = Column(DateTime, nullable=True)
