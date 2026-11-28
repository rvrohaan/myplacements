"""Student placement coach - the portal's answer to five questions:

    Which careers suit me?            /portal/me/career (+ /recommend)
    What skills am I missing?         /portal/me/readiness
    What should I do today?           /portal/me/today, /portal/me/plan
    Am I ready for this company?      /portal/me/drives/{id}/kit
    Where are my applications?        /portal/me/applications (+ /recovery)

plus the practice evidence that feeds readiness (/portal/me/practice/...).

Same rules as the rest of the portal: everything keys off the signed-in student
(``get_current_student``), never an id the caller could swap, and anything about
a drive is confined to the student's own college. Routes that call the model are
plain ``def`` so they run in the threadpool, and each has a per-student cap,
because every call is billed to the college.
"""

from datetime import date, datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student
from app.core.timeutil import local_today
from app.models.coach import (
    EXAM, GD, INTERVIEW, RECOVERY, ROADMAP, CoachUsage, PracticeAttempt, PrepKit, PrepPlan,
)
from app.models.company import Company, CompanyRole
from app.models.drive import Drive, DriveParticipant, DriveStatus, ParticipantStatus
from app.models.offer import Offer
from app.models.student import Student
from app.models.question_bank import ExamSession
from app.services import (
    ai_service, coach_ai, competencies, delivery, employer_target, entitlements, progress, question_bank,
    readiness,
)
from app.services.coach_ai import CoachUnavailable

router = APIRouter(prefix="/portal", tags=["portal-coach"])

#: Per-student daily caps on the billed calls.
MAX_PLANS_PER_DAY = 3
MAX_RECOMMENDATIONS_PER_DAY = 3
MAX_EVALUATIONS_PER_DAY = 40
MAX_TARGETS = 3
#: Below Gold's monthly allowance, so it still guards a day's burst on every plan.
MAX_QUESTION_SETS_PER_DAY = 5
MAX_GD_TURNS_PER_DAY = 80
MAX_GD_EVALUATIONS_PER_DAY = 5
MAX_GD_STUDENT_TURNS = 10
#: Only papers that need a fresh AI generation count; ones served from the
#: question bank are free.
MAX_EXAM_PAPERS_PER_DAY = 5


def _spend(db: Session, student: Student, kind: str, limit: int, message: str) -> None:
    """Count one billed call against today's allowance, or refuse it.

    Counted before the call is made, and committed with the caller's other
    writes - a failed call still spends one, which is what stops a student (or
    a script) retrying an expensive request in a tight loop.
    """
    today = local_today()
    row = (
        db.query(CoachUsage)
        .filter(CoachUsage.student_id == student.id, CoachUsage.day == today, CoachUsage.kind == kind)
        .first()
    )
    if row is None:
        row = CoachUsage(student_id=student.id, day=today, kind=kind, count=0)
        db.add(row)
    if row.count >= limit:
        raise HTTPException(status_code=429, detail=message)
    row.count += 1
    db.commit()


def _unavailable(exc: CoachUnavailable) -> HTTPException:
    return HTTPException(status_code=503, detail=str(exc))


def _since_midnight_utc() -> datetime:
    # Caps are a cost guard, not a ledger; a UTC day boundary is close enough.
    now = datetime.utcnow()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


# ---------------------------------------------------------------------------
# Career goals and the role recommender
# ---------------------------------------------------------------------------


class Target(BaseModel):
    role: str = Field(min_length=2, max_length=80)
    skills: list[str] = Field(default_factory=list, max_length=12)
    #: Set when the target is a particular employer's role, from "Target an
    #: employer". Kept so the Career page can say whose role it is.
    company_id: Optional[int] = None
    role_id: Optional[int] = None
    #: An employer typed by name - for a student with no college, or one not on
    #: the college's books. Ignored when company_id is set.
    company: Optional[str] = Field(default=None, max_length=120)


class CareerUpdate(BaseModel):
    targets: Optional[list[Target]] = None
    career_goal: Optional[str] = Field(default=None, max_length=1000)
    interests: Optional[str] = Field(default=None, max_length=500)
    expected_ctc: Optional[float] = Field(default=None, ge=0, le=200)
    location_preference: Optional[str] = Field(default=None, max_length=200)
    higher_studies_plan: Optional[bool] = None


def _career_out(db: Session, student: Student) -> dict:
    recs = student.career_recommendations or {}
    return {
        "targets": readiness.targets_of(student),
        "career_goal": student.career_goal,
        "interests": student.interests,
        "expected_ctc": student.expected_ctc,
        "location_preference": student.location_preference,
        "higher_studies_plan": bool(student.higher_studies_plan),
        "recommendations": recs.get("items") or [],
        "recommended_at": recs.get("generated_at"),
        # The college's roles meant for this student's programme - an MBA
        # student is not offered Embedded Systems Engineer.
        "catalogue_roles": [r["name"] for r in competencies.for_programme(
            competencies.effective(db, student.college_id), student.programme)],
    }


@router.get("/me/career")
def my_career(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    return _career_out(db, student)


@router.put("/me/career")
def update_my_career(
    payload: CareerUpdate,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """A student's own goals. None of this is the college's record - CGPA,
    branch and placement status stay out of reach here as in ``PUT /portal/me``."""
    data = payload.model_dump(exclude_unset=True)
    targets = data.pop("targets", None)
    if targets is not None:
        seen, clean = set(), []
        for t in targets:
            role = t["role"].strip()
            typed = None if t.get("company_id") else ((t.get("company") or "").strip() or None)
            # The same role at two employers is two targets.
            key = (role.lower(), t.get("company_id") or (typed or "").lower())
            if key in seen:
                continue
            seen.add(key)
            skills = list(dict.fromkeys(s.strip() for s in t.get("skills") or [] if s.strip()))
            entry = {"role": role, "skills": skills[:12]}
            if typed:
                entry["company"] = typed
            if t.get("company_id"):
                company = employer_target.own_company(db, student, t["company_id"])
                if company is None:
                    raise HTTPException(status_code=404, detail="Company not found")
                entry.update(company_id=company.id, company=company.name)
                role_row = db.get(CompanyRole, t["role_id"]) if t.get("role_id") else None
                if role_row is not None and role_row.company_id == company.id:
                    entry["role_id"] = role_row.id
                    # The employer's own list, unless the student wrote one.
                    if not entry["skills"]:
                        entry["skills"] = employer_target._skills(role_row.skills)[:12]
            clean.append(entry)
        if len(clean) > MAX_TARGETS:
            raise HTTPException(status_code=400, detail=f"Pick at most {MAX_TARGETS} target roles")
        student.career_targets = clean
    for field, value in data.items():
        if isinstance(value, str):
            value = value.strip() or None
        setattr(student, field, value)
    db.commit()
    db.refresh(student)
    return _career_out(db, student)


@router.post("/me/career/recommend")
def recommend_my_careers(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    recs = student.career_recommendations or {}
    stamps = [s for s in recs.get("history") or [] if s >= _since_midnight_utc().isoformat()]
    if len(stamps) >= MAX_RECOMMENDATIONS_PER_DAY:
        raise HTTPException(status_code=429, detail="You've refreshed your recommendations enough for today. Try again tomorrow.")
    entitlements.check(db, student, "career_advice")
    try:
        items = coach_ai.recommend_careers(student)
    except CoachUnavailable as exc:
        raise _unavailable(exc)
    now = datetime.utcnow().isoformat()
    student.career_recommendations = {"items": items, "generated_at": now, "history": stamps + [now]}
    entitlements.count(db, student, "career_advice")
    db.commit()
    db.refresh(student)
    return _career_out(db, student)


# ---------------------------------------------------------------------------
# Readiness
# ---------------------------------------------------------------------------


@router.get("/me/readiness")
def my_readiness(
    role: Optional[str] = None,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Readiness for every target role, or for one ``role`` asked about ad hoc."""
    if role and role.strip():
        return {"roles": [readiness.for_role(db, student, role.strip()[:80])]}
    roles = readiness.for_targets(db, student)
    # The day's figure per target role, for the Progress trend. Ad hoc roles
    # above are not kept: they are a question, not a goal.
    progress.snapshot(db, student, roles)
    db.commit()
    return {"roles": roles}


@router.get("/me/progress")
def my_progress(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """Readiness over time, exam sections over time, and the retakes the coach
    has booked - open (with any overdue) and done, with before and after."""
    return progress.view(db, student)


def _company_role(db: Session, company: Company, role_id: Optional[int]) -> Optional[CompanyRole]:
    if not role_id:
        return None
    row = db.get(CompanyRole, role_id)
    if row is None or row.company_id != company.id:
        raise HTTPException(status_code=404, detail="Role not found")
    return row


@router.get("/me/employers")
def my_employers(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """The employers on the college's books, with their live roles - what a
    student can target."""
    return employer_target.options(db, student)


@router.get("/me/employers/typed")
def my_typed_employer_gap(
    company_name: str,
    job_role: str,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """The gap analysis for an employer typed by name. Declared before the
    numeric route so "typed" is never read as a company id."""
    try:
        return employer_target.typed_in(db, student, company_name, (job_role or "")[:80])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/me/employers/{company_id}")
def my_employer_gap(
    company_id: int,
    role_id: Optional[int] = None,
    job_role: Optional[str] = None,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Work back from one employer: what the role asks, what the student can
    show, the gaps, the published bar, the company paper, and next steps."""
    company = employer_target.own_company(db, student, company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    role = _company_role(db, company, role_id)
    try:
        return employer_target.analyse(db, student, company, role=role, job_role=(job_role or "")[:80])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


# ---------------------------------------------------------------------------
# Practice evidence
# ---------------------------------------------------------------------------


class ExamStart(BaseModel):
    #: Blank means the company's general screening test.
    job_role: Optional[str] = Field(default=None, max_length=120)
    company_id: Optional[int] = None
    #: A company typed by name, when it is not one on the college's books - the
    #: only way a student with no college can aim a paper at an employer.
    company_name: Optional[str] = Field(default=None, max_length=120)


class ExamAnswerIn(BaseModel):
    position: int = Field(ge=0, le=59)
    choice: int = Field(ge=0, le=9)


def _own_company(db: Session, student: Student, company_id: Optional[int]) -> Optional[Company]:
    if not company_id:
        return None
    return (
        db.query(Company)
        .filter(Company.id == company_id, Company.college_id == student.college_id)
        .first()
    )


def _paper_error(exc: question_bank.PaperUnavailable) -> HTTPException:
    return HTTPException(status_code=503, detail=str(exc))


@router.post("/me/practice/exam", status_code=201)
async def start_exam(
    payload: ExamStart,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Set a mock exam paper, from the question bank where it can be.

    The paper comes back without its answers: each one is revealed by
    ``/answer`` once the student has committed to an option, and marked there.
    Starting a new paper closes any left open (see question_bank.start).
    """
    company = _own_company(db, student, payload.company_id)
    try:
        session = await question_bank.start(
            db, student,
            company_id=company.id if company else None,
            company_name=(company.name if company
                          else " ".join((payload.company_name or "").split()) or None),
            domain=company.domain if company else None,
            job_role=payload.job_role,
            generate=ai_service.generate_exam_questions,
            before_generate=lambda: _spend(
                db, student, "exam_paper", MAX_EXAM_PAPERS_PER_DAY,
                "You've set today's limit of new exam papers. Try again tomorrow."),
        )
    except question_bank.PaperUnavailable as exc:
        db.commit()  # an abandoned paper closed on the way in stays closed
        raise _paper_error(exc)
    db.commit()
    return question_bank.view(db, session)


@router.get("/me/practice/exam/current")
def current_exam(db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """The paper the student is part-way through, so a reload picks it back up."""
    session = question_bank.active(db, student)
    return question_bank.view(db, session) if session else None


@router.post("/me/practice/exam/{session_id}/answer")
def answer_exam(
    session_id: int,
    payload: ExamAnswerIn,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Lock in one answer and reveal it. The last answer finishes the paper and
    records it as a server-marked practice attempt."""
    session = db.get(ExamSession, session_id)
    if session is None or session.student_id != student.id:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        out = question_bank.answer(db, session, payload.position, payload.choice)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    db.commit()
    return out


class QuestionSetIn(BaseModel):
    job_role: str = Field(min_length=2, max_length=120)
    company_id: Optional[int] = None
    interview_type: Literal["mixed", "hr", "technical", "behavioural", "resume", "case"] = "mixed"


@router.post("/me/practice/interview/questions")
def interview_question_set(
    payload: QuestionSetIn,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Questions for one kind of interview. Resume-based questions are written
    from the student's own profile, so they differ for every student."""
    _spend(db, student, "questions", MAX_QUESTION_SETS_PER_DAY,
           "You've generated plenty of question sets today. Practise these, and come back tomorrow for more.")
    entitlements.check(db, student, "mock_interview")
    company = _own_company(db, student, payload.company_id)
    try:
        questions = coach_ai.interview_questions(
            student, job_role=payload.job_role, interview_type=payload.interview_type,
            company_name=company.name if company else "various companies",
            domain=(company.domain if company else None) or "N/A",
        )
    except CoachUnavailable as exc:
        raise _unavailable(exc)
    entitlements.count(db, student, "mock_interview")
    db.commit()
    return {"questions": questions, "interview_type": payload.interview_type}


class AnswerIn(BaseModel):
    question: str = Field(min_length=5, max_length=1000)
    answer: str = Field(min_length=20, max_length=4000)
    job_role: str = Field(min_length=2, max_length=120)
    company_id: Optional[int] = None
    #: "voice": the answer is a speech-recognition transcript of a spoken answer
    #: lasting ``duration_seconds``; delivery is then measured from it.
    mode: Literal["typed", "voice"] = "typed"
    duration_seconds: Optional[float] = Field(default=None, ge=3, le=600)


@router.post("/me/practice/interview/evaluate")
def evaluate_my_answer(
    payload: AnswerIn,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    used = (
        db.query(PracticeAttempt)
        .filter(
            PracticeAttempt.student_id == student.id,
            PracticeAttempt.kind == INTERVIEW,
            PracticeAttempt.created_at >= _since_midnight_utc(),
        )
        .count()
    )
    if used >= MAX_EVALUATIONS_PER_DAY:
        raise HTTPException(status_code=429, detail="That's a lot of practice for one day! Come back tomorrow for more feedback.")
    entitlements.check(db, student, "answer_feedback")
    company = _own_company(db, student, payload.company_id)
    if payload.mode == "voice" and not payload.duration_seconds:
        raise HTTPException(status_code=400, detail="A spoken answer needs its duration")
    # Measured here, not taken from the browser, so the numbers that feed the
    # readiness score come from one deterministic place.
    measured = delivery.metrics(payload.answer, payload.duration_seconds) if payload.mode == "voice" else None
    try:
        result = coach_ai.evaluate_answer(
            question=payload.question, answer=payload.answer, job_role=payload.job_role,
            company_name=company.name if company else "a typical campus recruiter",
            delivery=measured,
        )
    except CoachUnavailable as exc:
        raise _unavailable(exc)
    detail = {"question": payload.question, "scores": result["scores"], "mode": payload.mode,
              "strengths": result["strengths"], "improvements": result["improvements"]}
    if measured:
        detail["delivery"] = measured
    db.add(PracticeAttempt(
        student_id=student.id, college_id=student.college_id, kind=INTERVIEW,
        job_role=payload.job_role, company_id=company.id if company else None,
        score=result["overall"], detail=detail,
    ))
    entitlements.count(db, student, "answer_feedback")
    db.commit()
    return {**result, "delivery": measured}


# ---------------------------------------------------------------------------
# Group discussion practice
# ---------------------------------------------------------------------------

GD_TOPICS = [
    "Should campus placements weigh skills tests more than CGPA?",
    "Is AI going to create more jobs than it takes away in India?",
    "Work from home is here to stay",
    "Should India focus on manufacturing over services?",
    "Startups vs. established companies: where should freshers begin their careers?",
    "Social media does more harm than good to young professionals",
    "Is a four-day work week practical in India?",
    "Electric vehicles: is India ready?",
    "Should coding be compulsory in school?",
    "Freebies in elections: welfare or burden?",
    "Higher studies or a job straight after engineering?",
    "Cashless economy: boon or bane for rural India?",
]

_GD_SPEAKERS = {"you"} | {p["name"] for p in coach_ai.GD_PEERS}


@router.get("/me/practice/gd/topics")
def gd_topics(student: Student = Depends(get_current_student)):
    return {"topics": GD_TOPICS, "peers": coach_ai.GD_PEERS, "max_turns": MAX_GD_STUDENT_TURNS}


class GDLine(BaseModel):
    speaker: str = Field(max_length=20)
    text: str = Field(min_length=1, max_length=1200)


class GDIn(BaseModel):
    topic: str = Field(min_length=5, max_length=300)
    transcript: list[GDLine] = Field(default_factory=list, max_length=60)


def _check_transcript(payload: GDIn) -> int:
    """The transcript is the client's to hold (the GD is stateless on the
    server), so it is checked on every call. Returns the student's turn count."""
    if any(line.speaker not in _GD_SPEAKERS for line in payload.transcript):
        raise HTTPException(status_code=400, detail="Unknown speaker in the discussion")
    return sum(1 for line in payload.transcript if line.speaker == "you")


@router.post("/me/practice/gd/turn")
def gd_next_turn(payload: GDIn, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    """The simulated peers' next remarks. Call with the discussion so far: an
    empty transcript means the student let someone else open."""
    if _check_transcript(payload) > MAX_GD_STUDENT_TURNS:
        raise HTTPException(status_code=400, detail="That's a full discussion. Finish it to get your evaluation.")
    _spend(db, student, "gd_turn", MAX_GD_TURNS_PER_DAY, "That's enough discussion for today. Come back tomorrow.")
    try:
        lines = coach_ai.gd_turn(topic=payload.topic, transcript=[t.model_dump() for t in payload.transcript],
                                 student_name=(student.full_name or "the student").split(" ")[0])
    except CoachUnavailable as exc:
        raise _unavailable(exc)
    return {"messages": lines}


@router.post("/me/practice/gd/evaluate")
def gd_evaluate(payload: GDIn, db: Session = Depends(get_db), student: Student = Depends(get_current_student)):
    turns = _check_transcript(payload)
    if turns < 2:
        raise HTTPException(status_code=400, detail="Make at least two points before ending the discussion")
    _spend(db, student, "gd_eval", MAX_GD_EVALUATIONS_PER_DAY, "You've had five GDs evaluated today. Come back tomorrow.")
    entitlements.check(db, student, "group_discussion")
    try:
        result = coach_ai.gd_evaluate(topic=payload.topic, transcript=[t.model_dump() for t in payload.transcript],
                                      student_name=(student.full_name or "the student").split(" ")[0])
    except CoachUnavailable as exc:
        raise _unavailable(exc)
    db.add(PracticeAttempt(
        student_id=student.id, college_id=student.college_id, kind=GD, score=result["overall"],
        detail={"topic": payload.topic, "scores": result["scores"], "turns": turns,
                "strengths": result["strengths"], "improvements": result["improvements"]},
    ))
    entitlements.count(db, student, "group_discussion")
    db.commit()
    return result


@router.get("/me/practice/history")
def my_practice_history(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    rows = (
        db.query(PracticeAttempt)
        .filter(PracticeAttempt.student_id == student.id)
        .order_by(PracticeAttempt.created_at.desc(), PracticeAttempt.id.desc())
        .limit(30)
        .all()
    )
    return [
        {"id": r.id, "kind": r.kind, "job_role": r.job_role, "score": r.score,
         "created_at": r.created_at, "question": (r.detail or {}).get("question") or (r.detail or {}).get("topic"),
         "mode": (r.detail or {}).get("mode")}
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Plans and the daily coach
# ---------------------------------------------------------------------------


def _day_number(plan: PrepPlan, today: date) -> int:
    return max(1, min((today - plan.start_date).days + 1, len(plan.days or [])))


def _plan_out(plan: PrepPlan, today: date) -> dict:
    done = plan.completed or {}
    days = plan.days or []
    total = sum(len(d.get("tasks") or []) for d in days)
    return {
        "id": plan.id,
        "kind": plan.kind,
        "title": plan.title,
        "summary": plan.summary,
        "target_role": plan.target_role,
        "participant_id": plan.participant_id,
        "start_date": plan.start_date.isoformat(),
        "day_number": _day_number(plan, today),
        "finished": (today - plan.start_date).days + 1 > len(days),
        "days": days,
        "completed": sorted(done),
        "progress": {"done": len(done), "total": total},
        "extra": plan.extra,
        "created_at": plan.created_at,
    }


def _active_plans(db: Session, student: Student) -> list[PrepPlan]:
    return (
        db.query(PrepPlan)
        .filter(PrepPlan.student_id == student.id, PrepPlan.is_active.is_(True))
        .order_by(PrepPlan.created_at.desc(), PrepPlan.id.desc())
        .all()
    )


def _own_plan(db: Session, student: Student, plan_id: int) -> PrepPlan:
    plan = (
        db.query(PrepPlan)
        .filter(PrepPlan.id == plan_id, PrepPlan.student_id == student.id)
        .first()
    )
    if not plan:
        raise HTTPException(status_code=404, detail="Plan not found")
    return plan


def _plans_created_today(db: Session, student: Student) -> int:
    return (
        db.query(PrepPlan)
        .filter(PrepPlan.student_id == student.id, PrepPlan.created_at >= _since_midnight_utc())
        .count()
    )


@router.get("/me/plan")
def my_plans(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    today = local_today()
    plans = _active_plans(db, student)
    roadmap = next((p for p in plans if p.kind == ROADMAP), None)
    return {
        "roadmap": _plan_out(roadmap, today) if roadmap else None,
        "recovery": [_plan_out(p, today) for p in plans if p.kind == RECOVERY],
    }


class PlanRequest(BaseModel):
    role: Optional[str] = Field(default=None, max_length=80)
    minutes_per_day: int = Field(default=45, ge=20, le=120)
    #: Aim the plan at one employer: its role's skills, gaps and screening paper.
    company_id: Optional[int] = None
    role_id: Optional[int] = None


@router.post("/me/plan", status_code=201)
def create_my_plan(
    payload: PlanRequest,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """A fresh 30-day roadmap toward a target role. Replaces (archives) the
    current roadmap; recovery plans are left alone."""
    targets = readiness.targets_of(student)
    role = (payload.role or "").strip() or ("" if payload.role_id else (targets[0]["role"] if targets else ""))
    if not role and not (payload.company_id and payload.role_id):
        raise HTTPException(status_code=400, detail="Pick a target role on the Career page first")
    if _plans_created_today(db, student) >= MAX_PLANS_PER_DAY:
        raise HTTPException(status_code=429, detail="You've created enough plans for today. Try again tomorrow.")
    entitlements.check(db, student, "prep_plan")
    skills = next((t["skills"] for t in targets if t["role"].lower() == role.lower()), [])
    context, company = "", None
    if payload.company_id:
        company = employer_target.own_company(db, student, payload.company_id)
        if company is None:
            raise HTTPException(status_code=404, detail="Company not found")
        role_row = _company_role(db, company, payload.role_id)
        analysis = employer_target.analyse(db, student, company, role=role_row, job_role=role)
        role = analysis["role"]["title"]
        skills = employer_target._skills(role_row.skills) if role_row else skills
        context = employer_target.context_for_plan(analysis)
    score = readiness.for_role(db, student, role, explicit_skills=skills)
    try:
        plan = coach_ai.build_prep_plan(student, role=role, readiness=score,
                                        days=30, minutes_per_day=payload.minutes_per_day, context=context)
    except CoachUnavailable as exc:
        raise _unavailable(exc)
    for old in _active_plans(db, student):
        if old.kind == ROADMAP:
            old.is_active = False
    row = PrepPlan(
        student_id=student.id, kind=ROADMAP, target_role=role, title=plan["title"],
        summary=plan["summary"], days=plan["days"], completed={}, start_date=local_today(),
        extra={"readiness_at_start": score["score"],
               **({"company_id": company.id, "company": company.name} if company else {})},
    )
    db.add(row)
    entitlements.count(db, student, "prep_plan")
    db.commit()
    db.refresh(row)
    return _plan_out(row, local_today())


class TaskToggle(BaseModel):
    done: bool


@router.put("/me/plans/{plan_id}/tasks/{task_id}")
def toggle_task(
    plan_id: int,
    task_id: str,
    payload: TaskToggle,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    plan = _own_plan(db, student, plan_id)
    ids = {t["id"] for d in plan.days or [] for t in d.get("tasks") or []}
    if task_id not in ids:
        raise HTTPException(status_code=404, detail="Task not found")
    done = dict(plan.completed or {})
    if payload.done:
        done.setdefault(task_id, local_today().isoformat())
    else:
        done.pop(task_id, None)
    plan.completed = done  # reassign: JSON columns don't track in-place mutation
    db.commit()
    return _plan_out(plan, local_today())


@router.delete("/me/plans/{plan_id}", status_code=204)
def archive_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    _own_plan(db, student, plan_id).is_active = False
    db.commit()


def _streak(dates: set[date], today: date) -> int:
    """Consecutive days with at least one task done, ending today - or ending
    yesterday, so a streak is not shown as broken before today's work is in."""
    day = today if today in dates else today - timedelta(days=1)
    n = 0
    while day in dates:
        n += 1
        day -= timedelta(days=1)
    return n


@router.get("/me/today")
def my_today(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Today's short session: the current day of every active plan, recovery
    plans first because they are the more urgent. Progress is measured against
    the student's own last week, never against classmates."""
    today = local_today()
    plans = sorted(_active_plans(db, student), key=lambda p: p.kind != RECOVERY)
    tasks, dates = [], set()
    for p in plans:
        done = p.completed or {}
        for iso in done.values():
            try:
                dates.add(date.fromisoformat(iso))
            except (TypeError, ValueError):
                pass
        if (today - p.start_date).days + 1 > len(p.days or []):
            continue  # plan finished; its history still counts toward the streak
        n = _day_number(p, today)
        day = next((d for d in p.days if d.get("day") == n), None)
        for t in (day or {}).get("tasks") or []:
            tasks.append({**t, "plan_id": p.id, "plan_kind": p.kind, "plan_title": p.title,
                          "day": n, "focus": day.get("focus"), "done": t["id"] in done})
    week_start = today - timedelta(days=today.weekday())
    this_week = sum(1 for p in plans for iso in (p.completed or {}).values() if iso >= week_start.isoformat())
    last_week = sum(
        1 for p in plans for iso in (p.completed or {}).values()
        if (week_start - timedelta(days=7)).isoformat() <= iso < week_start.isoformat()
    )
    # Retakes due within two days, or already overdue: the daily coach's nudge.
    due = [progress.to_dict(r, today) for r in progress.open_for(db, student)
           if r.due_on <= today + timedelta(days=2)]
    from app.services import tech_radar

    return {
        "date": today.isoformat(),
        "reassessments_due": due,
        # New from the TechRadar at companies the student is aiming at.
        "tech_news": tech_radar.news_for(db, student, today),
        "tasks": tasks,
        "minutes": sum(t.get("minutes") or 0 for t in tasks),
        "streak": _streak(dates, today),
        "done_this_week": this_week,
        "done_last_week": last_week,
        "has_plan": bool(plans),
    }


# ---------------------------------------------------------------------------
# Company-specific prep kits
# ---------------------------------------------------------------------------


def _visible_drive(db: Session, student: Student, drive_id: int) -> tuple[Drive, Optional[DriveParticipant]]:
    """A drive this student may prepare for: one they applied to, or an upcoming
    one at their college. 404 otherwise - including another college's drive."""
    drive = (
        db.query(Drive)
        .join(Company, Drive.company_id == Company.id)
        .filter(Drive.id == drive_id, Company.college_id == student.college_id)
        .first()
    )
    if not drive:
        raise HTTPException(status_code=404, detail="Drive not found")
    participant = (
        db.query(DriveParticipant)
        .filter(DriveParticipant.drive_id == drive.id, DriveParticipant.student_id == student.id)
        .first()
    )
    if not participant and drive.status != DriveStatus.UPCOMING:
        raise HTTPException(status_code=404, detail="Drive not found")
    return drive, participant


def eligibility_checks(drive: Drive, student: Student) -> list[dict]:
    """The drive's stated bar, one line per criterion, with whether the student
    clears it. Mirrors the rule the apply endpoint enforces."""
    checks = []
    if drive.min_cgpa is not None:
        checks.append({"label": f"CGPA {drive.min_cgpa}+", "ok": (student.cgpa or 0) >= drive.min_cgpa,
                       "detail": f"Yours: {student.cgpa if student.cgpa is not None else 'not recorded'}"})
    if drive.max_backlogs is not None:
        checks.append({"label": f"At most {drive.max_backlogs} active backlog(s)",
                       "ok": (student.backlogs or 0) <= drive.max_backlogs,
                       "detail": f"Yours: {student.backlogs or 0}"})
    if drive.eligible_branches:
        branches = [b.strip() for b in drive.eligible_branches.split(",") if b.strip()]
        if branches:
            checks.append({"label": "Branch: " + ", ".join(branches),
                           "ok": student.branch.lower() in [b.lower() for b in branches],
                           "detail": f"Yours: {student.branch}"})
    checks.append({"label": "Resume uploaded", "ok": bool(student.resume_url),
                   "detail": "Needed to apply"})
    return checks


def _kit_rounds(drive: Drive) -> list[str]:
    return [r.name or f"Round {r.round_number}" for r in drive.rounds]


@router.get("/me/drives/{drive_id}/kit")
def my_prep_kit(
    drive_id: int,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    drive, participant = _visible_drive(db, student, drive_id)
    kit = db.query(PrepKit).filter(PrepKit.drive_id == drive.id).first()
    score = readiness.for_role(db, student, drive.job_role, job_description=drive.job_description)
    return {
        "drive": {
            "id": drive.id, "company_id": drive.company_id, "company_name": drive.company_name,
            "job_role": drive.job_role, "drive_date": drive.drive_date, "mode": drive.mode,
            "ctc_offered": drive.ctc_offered, "location": drive.location,
            "registration_deadline": drive.registration_deadline, "status": drive.status,
            "rounds": _kit_rounds(drive),
        },
        "applied": participant is not None,
        "eligibility": eligibility_checks(drive, student),
        "readiness": score,
        "kit": kit.content if kit else None,
    }


@router.post("/me/drives/{drive_id}/kit")
def generate_prep_kit(
    drive_id: int,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Generate the drive's shared kit if nobody has yet. Idempotent: a second
    student - or a double click - gets the kit already on file, free."""
    drive, _ = _visible_drive(db, student, drive_id)
    if not db.query(PrepKit).filter(PrepKit.drive_id == drive.id).first():
        try:
            content = coach_ai.build_prep_kit(company=drive.company, drive=drive, rounds=_kit_rounds(drive))
        except CoachUnavailable as exc:
            raise _unavailable(exc)
        db.add(PrepKit(drive_id=drive.id, content=content))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()  # another student's generation landed first; keep theirs
    return my_prep_kit(drive_id, db, student)


# ---------------------------------------------------------------------------
# Application tracker and the recovery plan
# ---------------------------------------------------------------------------

STAGES = ["Applied", "Shortlisted", "Assessment", "Interview", "Offer"]

_STAGE_OF = {
    ParticipantStatus.REGISTERED: 0,
    ParticipantStatus.SHORTLISTED: 1,
    ParticipantStatus.ATTENDED: 2,
    ParticipantStatus.APTITUDE_CLEARED: 3,
    ParticipantStatus.IN_PROCESS: 3,
    ParticipantStatus.TECHNICAL_CLEARED: 3,
    ParticipantStatus.HR_CLEARED: 3,
    ParticipantStatus.SELECTED: 4,
}


def stage_of(p: DriveParticipant) -> tuple[int, str]:
    """(index into STAGES reached, outcome) for one application.

    A rejection or withdrawal is placed at the furthest stage the round results
    show the student got to, so "rejected after the interview" and "rejected
    at shortlisting" read differently - they need different recovery plans.
    """
    if p.status in _STAGE_OF:
        return _STAGE_OF[p.status], "selected" if p.status == ParticipantStatus.SELECTED else "active"
    results = p.round_results or []
    if any(r.passed for r in results):
        reached = 3
    elif any(r.appeared for r in results):
        reached = 2
    else:
        reached = 0
    return reached, "rejected" if p.status == ParticipantStatus.REJECTED else "withdrawn"


def _application_out(p: DriveParticipant, offer: Optional[Offer], recovery_id: Optional[int]) -> dict:
    drive = p.drive
    reached, outcome = stage_of(p)
    by_round = {r.round_id: r for r in p.round_results or []}
    return {
        "id": p.id,
        "drive_id": drive.id,
        "company_name": drive.company_name,
        "job_role": drive.job_role,
        "drive_date": drive.drive_date,
        "drive_status": drive.status,
        "status": p.status,
        "stage_index": reached,
        "stage": STAGES[reached],
        "outcome": outcome,
        "rejection_reason": p.rejection_reason,
        "registered_at": p.registered_at,
        "rounds": [
            {"name": r.name or f"Round {r.round_number}",
             "appeared": by_round[r.id].appeared if r.id in by_round else None,
             "passed": by_round[r.id].passed if r.id in by_round else None}
            for r in drive.rounds
        ],
        "offer": {"ctc": offer.ctc, "status": offer.status, "role": offer.role} if offer else None,
        "recovery_plan_id": recovery_id,
    }


@router.get("/me/applications")
def my_applications(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    parts = (
        db.query(DriveParticipant)
        .filter(DriveParticipant.student_id == student.id)
        .order_by(DriveParticipant.registered_at.desc(), DriveParticipant.id.desc())
        .all()
    )
    offers = {o.drive_id: o for o in db.query(Offer).filter(Offer.student_id == student.id) if o.drive_id}
    recovery = {
        p.participant_id: p.id
        for p in db.query(PrepPlan).filter(
            PrepPlan.student_id == student.id, PrepPlan.kind == RECOVERY, PrepPlan.participant_id.isnot(None)
        )
    }
    apps = [_application_out(p, offers.get(p.drive_id), recovery.get(p.id)) for p in parts]
    counts = {s: 0 for s in STAGES}
    for a in apps:
        if a["outcome"] in ("active", "selected"):
            counts[a["stage"]] += 1
    return {"stages": STAGES, "counts": counts, "applications": apps}


@router.get("/me/offers")
def my_offers(
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """Every offer the student holds, side by side, with how each one sits
    against the goals they set on the Career page. The comparison is
    information, not a recommendation: which offer to take is theirs to decide."""
    offers = (
        db.query(Offer)
        .filter(Offer.student_id == student.id)
        .order_by(Offer.created_at.desc(), Offer.id.desc())
        .all()
    )
    pref = [p.strip().lower() for p in (student.location_preference or "").split(",") if p.strip()]
    best_ctc = max((o.ctc for o in offers if o.ctc is not None), default=None)
    out = []
    for o in offers:
        company = o.company or (o.drive.company if o.drive else None)
        location = o.location or (o.drive.location if o.drive else None)
        out.append({
            "id": o.id,
            "company_name": company.name if company else None,
            "role": o.role or (o.drive.job_role if o.drive else None),
            "ctc": o.ctc,
            "location": location,
            "joining_date": o.joining_date,
            "status": o.status,
            "is_dream_offer": bool(o.is_dream_offer),
            "highest_ctc": o.ctc is not None and o.ctc == best_ctc and len(offers) > 1,
            "meets_expected_ctc": (o.ctc >= student.expected_ctc) if (o.ctc is not None and student.expected_ctc) else None,
            "preferred_location": (
                any(p in (location or "").lower() for p in pref) if pref and location else None
            ),
            "sector": company.sector if company else None,
        })
    return {"expected_ctc": student.expected_ctc, "location_preference": student.location_preference, "offers": out}


def next_drives(db: Session, student: Student, limit: int = 3) -> list[dict]:
    """Upcoming drives the student is eligible for and has not applied to,
    best readiness first - the "where to next" of a recovery plan."""
    from app.routers.portal import _is_eligible

    applied = {p.drive_id for p in db.query(DriveParticipant).filter(DriveParticipant.student_id == student.id)}
    drives = (
        db.query(Drive)
        .join(Company, Drive.company_id == Company.id)
        .filter(Company.college_id == student.college_id, Drive.status == DriveStatus.UPCOMING)
        .all()
    )
    ev = readiness.gather(db, student)
    out = []
    for d in drives:
        if d.id in applied or not _is_eligible(d, student):
            continue
        r = readiness.for_role(db, student, d.job_role, job_description=d.job_description, evidence=ev)
        # Stored in a JSON column, so dates go in as ISO strings.
        out.append({"drive_id": d.id, "company_name": d.company_name, "job_role": d.job_role,
                    "drive_date": d.drive_date.isoformat() if d.drive_date else None,
                    "readiness": r["score"]})
    out.sort(key=lambda x: -(x["readiness"] or 0))
    return out[:limit]


@router.post("/me/applications/{participant_id}/recovery", status_code=201)
def create_recovery_plan(
    participant_id: int,
    db: Session = Depends(get_db),
    student: Student = Depends(get_current_student),
):
    """After a rejection: the probable reasons, what to work on, a seven-day
    plan, and the next suitable drives. One per application."""
    p = (
        db.query(DriveParticipant)
        .filter(DriveParticipant.id == participant_id, DriveParticipant.student_id == student.id)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Application not found")
    if p.status != ParticipantStatus.REJECTED:
        raise HTTPException(status_code=400, detail="A recovery plan is for applications that were not selected")
    existing = (
        db.query(PrepPlan)
        .filter(PrepPlan.student_id == student.id, PrepPlan.kind == RECOVERY, PrepPlan.participant_id == p.id)
        .first()
    )
    if existing:
        existing.is_active = True
        db.commit()
        return _plan_out(existing, local_today())
    if _plans_created_today(db, student) >= MAX_PLANS_PER_DAY:
        raise HTTPException(status_code=429, detail="You've created enough plans for today. Try again tomorrow.")
    entitlements.check(db, student, "prep_plan")

    drive = p.drive
    reached, _ = stage_of(p)
    score = readiness.for_role(db, student, drive.job_role, job_description=drive.job_description)
    try:
        diagnosis = coach_ai.diagnose_rejection(
            student, company_name=drive.company_name or "the company", job_role=drive.job_role,
            stage_reached=STAGES[reached], rejection_reason=p.rejection_reason, readiness=score,
        )
        context = (
            "\nThis is a RECOVERY plan after a rejection at " f"{drive.company_name} ({STAGES[reached]} stage).\n"
            "Diagnosis:\n- Probable reasons: " + "; ".join(diagnosis["probable_reasons"]) +
            "\n- Competencies to improve: " + "; ".join(diagnosis["competencies"]) +
            "\nFocus every day on those competencies; end with a practice assessment on day 7."
        )
        plan = coach_ai.build_prep_plan(student, role=drive.job_role, readiness=score,
                                        days=7, minutes_per_day=45, context=context)
    except CoachUnavailable as exc:
        raise _unavailable(exc)

    row = PrepPlan(
        student_id=student.id, kind=RECOVERY, target_role=drive.job_role, participant_id=p.id,
        title=f"Bounce back: {drive.company_name}", summary=plan["summary"], days=plan["days"],
        completed={}, start_date=local_today(),
        extra={**diagnosis, "next_drives": next_drives(db, student), "stage_reached": STAGES[reached]},
    )
    db.add(row)
    db.flush()
    # The plan ends with a practice assessment; book it, so the retake is
    # scheduled and its result lands next to the baseline.
    progress.after_recovery_plan(db, student, row, company_id=drive.company_id, job_role=drive.job_role)
    entitlements.count(db, student, "prep_plan")
    db.commit()
    db.refresh(row)
    return _plan_out(row, local_today())
