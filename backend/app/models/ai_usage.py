"""One row per Claude API call: who caused it, what for, and what it cost.

Before this, the only trace of AI spend was the monthly invoice - no way to say
which feature, college or student it came from, and so no way to price a plan
against it. The ledger is written by ``services.ai_usage.record`` right after
every call, in its own transaction, so a request that fails afterwards still
leaves the spend it caused on the books.
"""

from datetime import datetime

from sqlalchemy import Column, DateTime, Float, ForeignKey, Index, Integer, String

from app.core.database import Base


class AIUsage(Base):
    __tablename__ = "ai_usage"
    __table_args__ = (
        Index("ix_ai_usage_college_created", "college_id", "created_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    #: Null for platform-wide work (the daily opportunity scan) and for the
    #: platform owner's own calls.
    college_id = Column(Integer, ForeignKey("colleges.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    #: What the call was for: "coach.plan", "exam.paper", "radar.scan", ...
    feature = Column(String(60), nullable=False, index=True)
    #: The model that actually answered - after a refusal fallback, not
    #: necessarily the one asked for.
    model = Column(String(60), nullable=False)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    cache_read_tokens = Column(Integer, nullable=False, default=0)
    cache_write_tokens = Column(Integer, nullable=False, default=0)
    web_searches = Column(Integer, nullable=False, default=0)
    #: Estimated from the published list price at the time of the call.
    cost_usd = Column(Float, nullable=False, default=0.0)
    request_id = Column(String(80), nullable=True)
