"""Diagnose -> learn -> reassess: the loop that turns practice into progress.

Three things happen here, all driven by events the student already causes:

* Each time readiness is computed for the student, the day's figure per target
  role is kept (``snapshot``), so the portal can show a trend.
* A server-marked exam (``after_exam``) first closes any open reassessment it
  answers - same paper, same section - with a result, then opens one for every
  section that came out weak, due a week later. Closing before opening means a
  retake that is still weak shows its progress *and* sets the next retake.
* A recovery plan after a rejection (``after_recovery_plan``) books a retake of
  that company's paper for the plan's last day, which is what the plan already
  tells the student to do.

Nothing here calls the AI or runs on a schedule. An overdue reassessment is just
an open one whose date has passed; the portal shows it as such.
"""

from datetime import date, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from app.core.timeutil import local_today
from app.models.coach import PracticeAttempt, PrepPlan
from app.models.company import Company
from app.models.progress import (
    DONE,
    EXAM_SECTION,
    OPEN,
    RECOVERY,
    ReadinessSnapshot,
    Reassessment,
)
from app.models.student import Student

#: A section scoring below this, on at least MIN_SECTION_QUESTIONS questions,
#: earns a reassessment. One wrong answer out of one is not a diagnosis.
WEAK_SECTION = 60.0
MIN_SECTION_QUESTIONS = 2
#: How long a student gets before the retake is due.
RETAKE_AFTER = timedelta(days=7)
#: How far back the trend reaches.
TREND_DAYS = 90
OVERALL = "Overall"


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------


def snapshot(db: Session, student: Student, roles: list[dict], today: Optional[date] = None) -> None:
    """Keep today's readiness per role. Later in the same day overwrites earlier:
    the day's figure is where the student finished it."""
    today = today or local_today()
    existing = {
        r.role: r for r in db.query(ReadinessSnapshot).filter(
            ReadinessSnapshot.student_id == student.id, ReadinessSnapshot.day == today)
    }
    for r in roles:
        role = (r.get("role") or "")[:120]
        if not role:
            continue
        row = existing.get(role)
        if row is None:
            row = ReadinessSnapshot(student_id=student.id, role=role, day=today)
            db.add(row)
        row.score = r.get("score")
        row.components = {c["key"]: c["score"] for c in r.get("components") or []}


# ---------------------------------------------------------------------------
# Reassessments
# ---------------------------------------------------------------------------


def _pct(pair) -> Optional[float]:
    if isinstance(pair, (list, tuple)) and len(pair) == 2 and pair[1]:
        return round(pair[0] / pair[1] * 100, 1)
    return None


def after_exam(db: Session, student: Student, attempt: PracticeAttempt, paper_key: str) -> dict:
    """Close what this paper answers, then open what it shows is weak.
    Returns {"closed": [...], "opened": [...]} for the response."""
    by_cat = (attempt.detail or {}).get("by_category") or {}
    now = datetime.utcnow()
    closed: list[Reassessment] = []
    for r in db.query(Reassessment).filter(
        Reassessment.student_id == student.id, Reassessment.status == OPEN,
        Reassessment.paper_key == paper_key,
    ):
        if r.topic == OVERALL:
            result = attempt.score
        else:
            pair = by_cat.get(r.topic)
            # The paper did not cover this section (a small or abandoned one):
            # it stays open rather than being closed on no evidence.
            if not (isinstance(pair, (list, tuple)) and len(pair) == 2
                    and pair[1] >= MIN_SECTION_QUESTIONS):
                continue
            result = _pct(pair)
        r.status, r.result, r.result_attempt_id, r.completed_at = DONE, result, attempt.id, now
        closed.append(r)

    opened: list[Reassessment] = []
    open_topics = {
        t for (t,) in db.query(Reassessment.topic).filter(
            Reassessment.student_id == student.id, Reassessment.status == OPEN,
            Reassessment.paper_key == paper_key)
    }
    for topic, pair in sorted(by_cat.items()):
        pct = _pct(pair)
        if pct is None or pair[1] < MIN_SECTION_QUESTIONS or pct >= WEAK_SECTION:
            continue
        if topic in open_topics:
            continue
        r = Reassessment(
            student_id=student.id, college_id=student.college_id, kind=EXAM_SECTION,
            topic=topic[:120], paper_key=paper_key, company_id=attempt.company_id,
            job_role=attempt.job_role, baseline=pct, due_on=local_today() + RETAKE_AFTER,
            source_attempt_id=attempt.id,
        )
        db.add(r)
        opened.append(r)
    db.flush()
    return {"closed": [to_dict(r) for r in closed], "opened": [to_dict(r) for r in opened]}


def after_recovery_plan(db: Session, student: Student, plan: PrepPlan, *, company_id: Optional[int],
                        job_role: Optional[str]) -> Optional[Reassessment]:
    """Book the retake the recovery plan ends with: the same company's paper,
    due on the plan's last day. The baseline is the student's last marked paper
    of that kind, if they have sat one."""
    from app.services.question_bank import SERVER_MARKED, paper_key

    company = db.get(Company, company_id) if company_id else None
    if company is not None and company.college_id != student.college_id:
        company = None
    key = paper_key(company.name if company else None, job_role)
    if db.query(Reassessment.id).filter(
        Reassessment.student_id == student.id, Reassessment.plan_id == plan.id
    ).first():
        return None

    baseline = None
    for a in (db.query(PracticeAttempt)
              .filter(PracticeAttempt.student_id == student.id, PracticeAttempt.kind == "exam",
                      PracticeAttempt.company_id == (company.id if company else None))
              .order_by(PracticeAttempt.created_at.desc()).limit(20)):
        d = a.detail or {}
        if d.get("marked") == SERVER_MARKED and (a.job_role or None) == (job_role or None):
            baseline = a.score
            break

    r = Reassessment(
        student_id=student.id, college_id=student.college_id, kind=RECOVERY, topic=OVERALL,
        paper_key=key, company_id=company.id if company else None, job_role=job_role,
        baseline=baseline, due_on=plan.start_date + timedelta(days=max(len(plan.days or []), 1) - 1),
        plan_id=plan.id,
    )
    db.add(r)
    db.flush()
    return r


def to_dict(r: Reassessment, today: Optional[date] = None) -> dict:
    today = today or local_today()
    return {
        "id": r.id,
        "kind": r.kind,
        "topic": r.topic,
        "company_id": r.company_id,
        "job_role": r.job_role,
        "baseline": r.baseline,
        "result": r.result,
        "change": (round(r.result - r.baseline, 1)
                   if r.result is not None and r.baseline is not None else None),
        "due_on": r.due_on.isoformat(),
        "status": r.status,
        "overdue": r.status == OPEN and r.due_on < today,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "plan_id": r.plan_id,
    }


def open_for(db: Session, student: Student) -> list[Reassessment]:
    return (db.query(Reassessment)
            .filter(Reassessment.student_id == student.id, Reassessment.status == OPEN)
            .order_by(Reassessment.due_on, Reassessment.id).all())


# ---------------------------------------------------------------------------
# The progress view
# ---------------------------------------------------------------------------


def view(db: Session, student: Student) -> dict:
    """Everything the Progress page draws, in one call."""
    from app.services.question_bank import SERVER_MARKED

    today = local_today()
    since = today - timedelta(days=TREND_DAYS)
    roles: dict[str, list[dict]] = {}
    for s in (db.query(ReadinessSnapshot)
              .filter(ReadinessSnapshot.student_id == student.id, ReadinessSnapshot.day >= since)
              .order_by(ReadinessSnapshot.day)):
        roles.setdefault(s.role, []).append(
            {"day": s.day.isoformat(), "score": s.score, "components": s.components or {}})

    # Exam sections over time, from server-marked papers only - the browser-
    # marked ones from before the question bank are not evidence.
    sections: dict[str, list[dict]] = {}
    papers = []
    attempts = (db.query(PracticeAttempt)
                .filter(PracticeAttempt.student_id == student.id, PracticeAttempt.kind == "exam")
                .order_by(PracticeAttempt.created_at.desc()).limit(60).all())
    for a in reversed(attempts):
        d = a.detail or {}
        if d.get("marked") != SERVER_MARKED:
            continue
        papers.append({"id": a.id, "at": a.created_at.isoformat(), "score": a.score,
                       "job_role": a.job_role, "company_id": a.company_id})
        for topic, pair in (d.get("by_category") or {}).items():
            pct = _pct(pair)
            if pct is not None:
                sections.setdefault(topic, []).append(
                    {"at": a.created_at.isoformat(), "pct": pct, "questions": pair[1]})

    open_rows = open_for(db, student)
    done_rows = (db.query(Reassessment)
                 .filter(Reassessment.student_id == student.id, Reassessment.status == DONE)
                 .order_by(Reassessment.completed_at.desc()).limit(20).all())
    companies = {c.id: c.name for c in db.query(Company).filter(
        Company.id.in_({r.company_id for r in open_rows + done_rows if r.company_id} or {0}))}

    def with_company(r: Reassessment) -> dict:
        return {**to_dict(r, today), "company": companies.get(r.company_id)}

    return {
        "roles": [{"role": k, "points": v} for k, v in roles.items()],
        "sections": [{"topic": k, "points": v} for k, v in sorted(sections.items())],
        "papers": papers[-20:],
        "reassessments": {
            "open": [with_company(r) for r in open_rows],
            "done": [with_company(r) for r in done_rows],
        },
    }
