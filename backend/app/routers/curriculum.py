"""The curriculum-gap report (``services.curriculum``), for the people who can
change a curriculum: the college's leadership across every department, and a
department coordinator for their own."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_staff
from app.core.roles import LEADERSHIP_ROLES
from app.core.tenant import get_current_college
from app.models.college import College
from app.models.user import User, UserRole
from app.services import curriculum

router = APIRouter(prefix="/curriculum", tags=["curriculum"], dependencies=[Depends(get_current_staff)])


def _branch_for(user: User, branch: Optional[str]) -> Optional[str]:
    """Leadership choose freely; a coordinator with a department sees only it."""
    if user.role in LEADERSHIP_ROLES:
        return branch
    if user.role == UserRole.DEPARTMENT_COORDINATOR:
        return user.department or branch
    raise HTTPException(status_code=403, detail="Insufficient permissions")


@router.get("/gaps")
def gaps(
    batch_year: Optional[int] = Query(default=None, ge=2000, le=2045),
    branch: Optional[str] = Query(default=None, max_length=80),
    programme: Optional[str] = Query(default=None, max_length=80),
    college: College = Depends(get_current_college),
    user: User = Depends(get_current_staff),
    db: Session = Depends(get_db),
):
    branch = _branch_for(user, (branch or "").strip() or None)
    out = curriculum.report(db, college.id, batch_year=batch_year, branch=branch,
                            programme=(programme or "").strip() or None)
    out["filters"] = curriculum.filters(db, college.id)
    out["locked_branch"] = user.department if user.role == UserRole.DEPARTMENT_COORDINATOR and user.department else None
    return out
