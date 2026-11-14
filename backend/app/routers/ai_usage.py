"""AI spend, for the platform owner.

Platform-wide on purpose: the question it answers is "what does a student cost
us in AI, and is a plan price above that?" - a pricing decision, not something
a college's staff act on. Super admin only.
"""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.models.user import User, UserRole
from app.services import ai_usage

router = APIRouter(prefix="/ai-usage", tags=["ai-usage"])


@router.get("")
def usage_report(
    days: int = Query(30, ge=1, le=365),
    college_id: Optional[int] = None,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN)),
):
    return ai_usage.report(db, days=days, college_id=college_id)
