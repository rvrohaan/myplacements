"""Who has an account on MyJobCoach, for the platform owner.

Platform-wide on purpose: the console's answer to "how many people are on
this, and is it growing?" - every college, plus the students and employers who
signed up on their own. Super admin only; no college's staff see it.

A "self sign-up" is an account nobody provisioned: an independent student
(student host) or an employer's HR (recruiter host). Both are created with no
college and stay inactive until their email is confirmed, so "pending" counts
the sign-ups that never clicked the link.
"""

import csv
import io
from collections import Counter
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.timeutil import local_now, local_today, to_local, to_naive_utc
from app.models.college import College
from app.models.user import User, UserRole

router = APIRouter(prefix="/accounts", tags=["accounts"])

_owner = require_roles(UserRole.SUPER_ADMIN)
SELF_SIGNUP_ROLES = (UserRole.STUDENT, UserRole.EMPLOYER)
NO_COLLEGE = "No college (self sign-up)"


def is_self_signup(u: User) -> bool:
    return u.role in SELF_SIGNUP_ROLES and u.college_id is None


def _cell(value) -> str:
    """A CSV cell a spreadsheet will not execute. Names are typed by the
    people signing up; one starting with "=" would otherwise run in Excel."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _filtered(db: Session, role: Optional[UserRole], college_id: Optional[int]):
    q = db.query(User)
    if role:
        q = q.filter(User.role == role)
    if college_id is not None:
        q = q.filter(User.college_id == college_id)
    return q


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(_owner)):
    users = db.query(User).all()
    colleges = {c.id: c.name for c in db.query(College.id, College.name)}

    now = local_now()
    month_start = to_naive_utc(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0))
    week_ago = to_naive_utc(now) - timedelta(days=7)

    def joined_since(u: User, since) -> bool:
        return u.created_at is not None and u.created_at >= since

    self_signups = [u for u in users if is_self_signup(u)]

    by_college = Counter(colleges.get(u.college_id, NO_COLLEGE) if u.college_id else NO_COLLEGE
                         for u in users if u.role != UserRole.SUPER_ADMIN)

    # The last twelve months on the local calendar, oldest first, zeros kept so
    # a quiet month shows as one rather than vanishing from the chart.
    today = local_today()
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    months.reverse()
    per_month = Counter(to_local(u.created_at).strftime("%Y-%m") for u in users if u.created_at)

    return {
        "total": len(users),
        "new_this_month": sum(joined_since(u, month_start) for u in users),
        "new_last_7_days": sum(joined_since(u, week_ago) for u in users),
        "active": sum(bool(u.is_active) for u in users),
        "self_signups": len(self_signups),
        "self_signups_pending": sum(u.email_verified_at is None for u in self_signups),
        "colleges": len(colleges),
        "by_role": [{"role": r.value, "count": n}
                    for r, n in Counter(u.role for u in users).most_common()],
        "by_college": [{"name": name, "count": n} for name, n in by_college.most_common()],
        "by_month": [{"month": mo, "count": per_month.get(mo, 0)} for mo in months],
    }


EXPORT_COLUMNS = ["Name", "Email", "Role", "College", "How created", "Email confirmed",
                  "Active", "Created (IST)"]


@router.get("/export.csv")
def export_csv(
    role: Optional[UserRole] = None,
    college_id: Optional[int] = None,
    db: Session = Depends(get_db),
    _: User = Depends(_owner),
):
    colleges = {c.id: c.name for c in db.query(College.id, College.name)}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_COLUMNS)
    for u in _filtered(db, role, college_id).order_by(User.created_at.desc(), User.id.desc()):
        self_signup = is_self_signup(u)
        created = to_local(u.created_at)
        w.writerow([
            _cell(u.full_name),
            _cell(u.email),
            u.role.value,
            _cell(colleges.get(u.college_id, "") if u.college_id else ""),
            "Self sign-up" if self_signup else "Provisioned",
            # Provisioned accounts never get a confirmation link: blank, not "no".
            ("yes" if u.email_verified_at else "no") if self_signup else "",
            "yes" if u.is_active else "no",
            created.strftime("%Y-%m-%d %H:%M") if created else "",
        ])
    stamp = local_today().isoformat()
    return StreamingResponse(
        iter(["﻿" + buf.getvalue()]),  # BOM so Excel reads names as UTF-8
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="myjobcoach-accounts-{stamp}.csv"'},
    )
