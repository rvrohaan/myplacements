"""Free, Premium, Gold: what each plan includes, and spending against it.

The features that cost real AI money per student are metered, by the
calendar month - and so is the company directory: how many different
companies' full profiles (details, links and current openings) a student can
open a month (``company_profile``; reopening one is free). Everything a student needs to find and apply for jobs - job
discovery, eligibility, the passport, achievements, progress, prep kits, mock
exams from the question bank - is free on every plan and is not listed here.

``check`` then ``count`` is the gate: ``check`` refuses with ``QuotaExceeded``
once the month's allowance is spent; ``count`` records a use after the AI call
succeeded. Counts live in
``coach_usage`` (one row per student, day and kind), which already backs the
daily anti-abuse caps; a month is a sum over its days.

What a plan does *not* buy, ever: recruiter visibility. Nothing in recruiting
or matching reads a student's plan, and a test holds that line.
"""

import calendar
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.timeutil import local_today
from app.models.coach import CoachUsage
from app.models.entitlement import FREE, GOLD, PREMIUM, RANK, PlanGrant
from app.models.student import Student

#: feature -> (label shown to students, {plan: monthly allowance}). Ordered as
#: the portal lists them.
FEATURES: dict[str, tuple[str, dict[str, int]]] = {
    "mock_interview": ("Mock interview question sets", {FREE: 1, PREMIUM: 3, GOLD: 10}),
    "answer_feedback": ("AI feedback on interview answers", {FREE: 8, PREMIUM: 30, GOLD: 100}),
    "group_discussion": ("Evaluated group discussions", {FREE: 1, PREMIUM: 4, GOLD: 10}),
    "prep_plan": ("AI study plans (30-day and recovery)", {FREE: 1, PREMIUM: 4, GOLD: 10}),
    "career_advice": ("AI career recommendations", {FREE: 1, PREMIUM: 3, GOLD: 10}),
    "resume_review": ("AI resume reviews", {FREE: 1, PREMIUM: 5, GOLD: 20}),
    "gap_report": ("AI skill-gap reports", {FREE: 1, PREMIUM: 5, GOLD: 20}),
    "role_resume": ("AI role-specific resumes", {FREE: 0, PREMIUM: 5, GOLD: 20}),
    "industry_projects": ("AI industry project ideas", {FREE: 0, PREMIUM: 5, GOLD: 20}),
    "research_ideas": ("AI research project ideas", {FREE: 0, PREMIUM: 3, GOLD: 10}),
    "company_profile": ("Company profiles", {FREE: 5, PREMIUM: 50, GOLD: 200}),
}

#: Features counted by something other than ``coach_usage`` - one row per
#: distinct thing used, so they are not counted with ``count``.
DISTINCT_FEATURES = {"company_profile"}

#: What a plan costs. Checkout (services.payments) charges exactly these.
PRICES_INR = {FREE: {"year": 0, "month": 0}, PREMIUM: {"year": 999, "month": 149},
              GOLD: {"year": 1999, "month": 299}}

#: Free forever, on every plan - listed so the portal can say so.
ALWAYS_FREE = [
    "Job and internship discovery, with published eligibility",
    "Browsing and searching the company directory",
    "Resume builder: build, download and save a version each semester",
    "Placement passport and verified achievements",
    "Mock exams from the question bank",
    "Progress tracking and retakes",
    "Target an employer: gaps and next steps",
    "Drive prep kits",
]

_LABEL = {FREE: "Free", PREMIUM: "Premium", GOLD: "Gold"}


class QuotaExceeded(Exception):
    """The month's allowance is spent. The message is written for the student."""


def _month_start(today: date) -> date:
    return today.replace(day=1)


def _next_month(today: date) -> date:
    return date(today.year + (today.month == 12), today.month % 12 + 1, 1)


def add_months(start: date, months: int) -> date:
    """The last day of a run of ``months`` from ``start``, inclusive: three
    months from 15 Jan end on 14 Apr."""
    m = start.month - 1 + months
    y, m = start.year + m // 12, m % 12 + 1
    return date(y, m, min(start.day, calendar.monthrange(y, m)[1])) - timedelta(days=1)


def active_grants(db: Session, student: Student, today: Optional[date] = None) -> list[PlanGrant]:
    today = today or local_today()
    conds = [PlanGrant.student_id == student.id]
    if student.college_id is not None:
        conds.append(PlanGrant.college_id == student.college_id)
    return (db.query(PlanGrant)
            .filter(or_(*conds), PlanGrant.revoked_at.is_(None), PlanGrant.starts_on <= today,
                    or_(PlanGrant.ends_on.is_(None), PlanGrant.ends_on >= today))
            .all())


def plan_of(db: Session, student: Student, today: Optional[date] = None) -> dict:
    """{"plan", "source": "personal"|"college"|None, "ends_on"} - the best grant
    in force. Between equal plans, the one that lasts longer is reported."""
    best = None
    for g in active_grants(db, student, today):
        key = (RANK.get(g.plan, 0), g.ends_on or date.max)
        if best is None or key > (RANK.get(best.plan, 0), best.ends_on or date.max):
            best = g
    if best is None:
        return {"plan": FREE, "source": None, "ends_on": None}
    return {"plan": best.plan, "source": "personal" if best.student_id else "college",
            "ends_on": best.ends_on.isoformat() if best.ends_on else None}


def used_this_month(db: Session, student: Student, feature: str, today: Optional[date] = None) -> int:
    today = today or local_today()
    if feature == "company_profile":
        from app.models.company_directory import DirectoryUnlock

        return (db.query(func.count(DirectoryUnlock.id))
                .filter(DirectoryUnlock.student_id == student.id,
                        DirectoryUnlock.month == _month_start(today)).scalar()) or 0
    total = (db.query(func.coalesce(func.sum(CoachUsage.count), 0))
             .filter(CoachUsage.student_id == student.id, CoachUsage.kind == feature,
                     CoachUsage.day >= _month_start(today), CoachUsage.day <= today)
             .scalar())
    return int(total or 0)


def _in_sentence(label: str) -> str:
    """"Mock interview sets" -> "mock interview sets", but "AI resume reviews"
    keeps its acronym."""
    first = label.split(" ", 1)[0]
    return label if first.isupper() else label[0].lower() + label[1:]


def _upgrade_hint(feature: str, plan: str) -> str:
    allowances = FEATURES[feature][1]
    for nxt in (PREMIUM, GOLD):
        if RANK[nxt] > RANK[plan] and allowances[nxt] > allowances[plan]:
            return f" {_LABEL[nxt]} includes {allowances[nxt]} a month."
    return ""


def check(db: Session, student: Student, feature: str, today: Optional[date] = None) -> None:
    """Refuse if this month's allowance is spent. Called before the AI call;
    ``count`` is called only once it has succeeded, so an answer the coach
    could not give does not cost the student one of their uses."""
    label, allowances = FEATURES[feature]
    today = today or local_today()
    plan = plan_of(db, student, today)["plan"]
    limit = allowances[plan]
    if limit == 0:
        raise QuotaExceeded(f"{label} aren't included in the {_LABEL[plan]} plan." + _upgrade_hint(feature, plan))
    if used_this_month(db, student, feature, today) >= limit:
        resets = _next_month(today)
        raise QuotaExceeded(
            f"You've used this month's {_in_sentence(label)} ({limit} on the {_LABEL[plan]} plan). "
            f"It resets on {resets.day} {resets.strftime('%b')}." + _upgrade_hint(feature, plan)
        )


def count(db: Session, student: Student, feature: str, today: Optional[date] = None) -> None:
    """Record one use. Flushes; the caller's commit makes it stick, together
    with whatever the call produced."""
    if feature not in FEATURES or feature in DISTINCT_FEATURES:
        raise ValueError(f"unknown metered feature {feature!r}")
    today = today or local_today()
    row = (db.query(CoachUsage)
           .filter(CoachUsage.student_id == student.id, CoachUsage.day == today, CoachUsage.kind == feature)
           .first())
    if row is None:
        row = CoachUsage(student_id=student.id, day=today, kind=feature, count=0)
        db.add(row)
    row.count += 1
    db.flush()


def summary(db: Session, student: Student, today: Optional[date] = None) -> dict:
    """What the portal shows: the plan, this month's use of each metered
    feature, and how the plans compare."""
    today = today or local_today()
    current = plan_of(db, student, today)
    plan = current["plan"]
    return {
        **current,
        "label": _LABEL[plan],
        "resets_on": _next_month(today).isoformat(),
        "features": [
            {"key": k, "label": label, "used": used_this_month(db, student, k, today), "limit": allow[plan]}
            for k, (label, allow) in FEATURES.items()
        ],
        "plans": [
            {"plan": p, "label": _LABEL[p], "price_inr": PRICES_INR[p],
             "allowances": {k: allow[p] for k, (_, allow) in FEATURES.items()}}
            for p in (FREE, PREMIUM, GOLD)
        ],
        "always_free": ALWAYS_FREE,
        "checkout": _checkout(db, student, today),
        "purchases": _purchases(db, student),
    }


def _checkout(db: Session, student: Student, today: date) -> dict:
    from app.services import payments  # payments builds on this module

    return payments.offers(db, payments.Buyer(student=student), today)


def _purchases(db: Session, student: Student) -> list[dict]:
    from app.services import payments

    return payments.purchases(db, payments.Buyer(student=student))
