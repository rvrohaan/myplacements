"""Mock exams served from a reusable bank and marked on the server.

The student still sees each answer the moment they give it - that is how people
learn from a mock - but only *after* the server has recorded their choice, so a
paper's score is what was actually answered, not what a browser reported.

Papers come from the bank first. A fresh AI paper is generated only when a
student has already seen every unretired question for that company and role,
and what it produces goes into the bank for everyone after them.
"""

import hashlib
import random
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from sqlalchemy.orm import Session

from app.models.coach import EXAM, PracticeAttempt
from app.models.question_bank import ExamQuestion, ExamSession
from app.models.student import Student
from app.services import progress, readiness

#: Questions on one paper - the size of the generated sets, and of a typical
#: campus screening section.
PAPER_SIZE = 15
#: Below this, a paper is not worth sitting; better to say so than serve three.
MIN_PAPER = 5
#: An unfinished paper older than this is not offered to resume.
RESUME_WINDOW = timedelta(hours=24)

#: Marked attempts carry this in their detail, so the passport and anything else
#: that needs to can tell them from the browser-marked records made before.
SERVER_MARKED = "server"


class PaperUnavailable(RuntimeError):
    """No paper could be put together. The message is safe to show a student."""


def _norm(text: Optional[str]) -> str:
    return " ".join((text or "").strip().lower().split())


def paper_key(company_name: Optional[str], job_role: Optional[str]) -> str:
    """What a request is matched on. No role is the company's general screening
    test; no company is the generic campus paper."""
    return f"{_norm(company_name) or 'general'}|{_norm(job_role) or 'general'}"[:200]


def fingerprint(question: str) -> str:
    return hashlib.sha256(_norm(question).encode()).hexdigest()


def store(db: Session, key: str, items: list[dict], *, company_label: Optional[str],
          job_role: Optional[str]) -> int:
    """Add generated questions to the bank, skipping any already there for this
    key. Returns how many were new."""
    have = {f for (f,) in db.query(ExamQuestion.fingerprint).filter(ExamQuestion.paper_key == key)}
    added = 0
    for item in items:
        fp = fingerprint(item["question"])
        if fp in have:
            continue
        have.add(fp)
        db.add(ExamQuestion(
            paper_key=key, company_label=company_label, job_role=job_role,
            category=(item.get("category") or "General")[:80], question=item["question"],
            options=item["options"], correct_index=item["correct_index"],
            explanation=item.get("explanation") or None, fingerprint=fp,
        ))
        added += 1
    db.flush()
    return added


def _seen_ids(db: Session, student_id: int, key: str) -> set[int]:
    seen: set[int] = set()
    for (ids,) in db.query(ExamSession.question_ids).filter(
        ExamSession.student_id == student_id, ExamSession.paper_key == key
    ):
        seen.update(ids or [])
    return seen


def _fresh(db: Session, key: str, seen: set[int]) -> list[ExamQuestion]:
    rows = (db.query(ExamQuestion)
            .filter(ExamQuestion.paper_key == key, ExamQuestion.retired.is_(False))
            .all())
    return [q for q in rows if q.id not in seen]


def _pick(pool: list[ExamQuestion], n: int, rng: random.Random) -> list[ExamQuestion]:
    """``n`` questions keeping the category mix: round-robin across categories,
    each shuffled, so a paper drawn from a big bank is not all quant."""
    by_cat: dict[str, list[ExamQuestion]] = defaultdict(list)
    for q in pool:
        by_cat[q.category].append(q)
    for qs in by_cat.values():
        rng.shuffle(qs)
    cats = sorted(by_cat)
    out: list[ExamQuestion] = []
    while len(out) < n and any(by_cat.values()):
        for c in cats:
            if by_cat[c] and len(out) < n:
                out.append(by_cat[c].pop())
    # Grouped by category on the page, the way the real tests run their sections.
    order = {c: i for i, c in enumerate(cats)}
    return sorted(out, key=lambda q: order[q.category])


def active(db: Session, student: Student) -> Optional[ExamSession]:
    """The paper the student is part-way through, if any - so a reload resumes it
    instead of abandoning it."""
    return (
        db.query(ExamSession)
        .filter(ExamSession.student_id == student.id, ExamSession.finished_at.is_(None),
                ExamSession.started_at >= datetime.utcnow() - RESUME_WINDOW)
        .order_by(ExamSession.started_at.desc())
        .first()
    )


def _close_abandoned(db: Session, student: Student) -> None:
    """Close every paper left open. One with answers is scored on what was
    answered: otherwise walking away after a bad start would erase it. Questions
    never answered are not counted against the student."""
    for s in db.query(ExamSession).filter(ExamSession.student_id == student.id,
                                          ExamSession.finished_at.is_(None)):
        _finish(db, s)


async def start(
    db: Session,
    student: Student,
    *,
    company_id: Optional[int],
    company_name: Optional[str],
    domain: Optional[str],
    job_role: Optional[str],
    generate: Callable[[Optional[str], str, str], Awaitable[list[dict]]],
    before_generate: Callable[[], None],
    rng: Optional[random.Random] = None,
) -> ExamSession:
    """Put a paper together and open a session for it.

    ``generate`` is the AI call (``ai_service.generate_exam_questions``);
    ``before_generate`` spends the student's allowance for it, and is only called
    when the bank has run out of questions this student has not seen.
    """
    rng = rng or random.Random()
    job_role = (job_role or "").strip()[:120] or None
    key = paper_key(company_name, job_role)
    _close_abandoned(db, student)

    seen = _seen_ids(db, student.id, key)
    pool = _fresh(db, key, seen)
    if len(pool) < PAPER_SIZE:
        before_generate()
        try:
            items = await generate(job_role, company_name or "various companies", domain or "N/A")
        except Exception as exc:  # the SDK's errors, a bad reply, a missing key
            if len(pool) < MIN_PAPER:
                raise PaperUnavailable(
                    "Could not set a new paper right now. Please try again in a few minutes."
                ) from exc
            items = []
        store(db, key, items, company_label=company_name, job_role=job_role)
        pool = _fresh(db, key, seen)
    if len(pool) < MIN_PAPER:
        raise PaperUnavailable("Could not set a paper for this company and role. Try a different role.")

    chosen = _pick(pool, PAPER_SIZE, rng)
    session = ExamSession(
        student_id=student.id, college_id=student.college_id, company_id=company_id,
        job_role=job_role, paper_key=key, question_ids=[q.id for q in chosen], answers={},
    )
    db.add(session)
    db.flush()
    return session


def _questions(db: Session, session: ExamSession) -> list[ExamQuestion]:
    rows = {q.id: q for q in db.query(ExamQuestion).filter(ExamQuestion.id.in_(session.question_ids))}
    return [rows[i] for i in session.question_ids if i in rows]


def answer(db: Session, session: ExamSession, position: int, choice: int) -> dict:
    """Record one answer, then reveal it. Raises ValueError on a second answer to
    the same question, a closed paper or an option that does not exist."""
    if session.finished_at is not None:
        raise ValueError("This paper is already finished.")
    if not 0 <= position < len(session.question_ids):
        raise ValueError("No such question on this paper.")
    if str(position) in (session.answers or {}):
        raise ValueError("You have already answered this question.")
    q = db.get(ExamQuestion, session.question_ids[position])
    if q is None:
        raise ValueError("No such question on this paper.")
    if not 0 <= choice < len(q.options):
        raise ValueError("No such option.")

    right = choice == q.correct_index
    q.served_count = (q.served_count or 0) + 1
    q.correct_count = (q.correct_count or 0) + int(right)
    # Reassigned, not mutated: a plain JSON column does not track in-place edits.
    session.answers = {**(session.answers or {}), str(position): choice}

    out = {"position": position, "chosen": choice, "correct": right,
           "correct_index": q.correct_index, "explanation": q.explanation, "result": None}
    if len(session.answers) == len(session.question_ids):
        attempt, loop = _finish(db, session)
        out["result"] = result_of(attempt)
        if out["result"] is not None:
            out["result"]["reassessments"] = loop
    return out


def _finish(db: Session, session: ExamSession) -> tuple[Optional[PracticeAttempt], Optional[dict]]:
    """Close a paper and, if anything was answered, record it - then let the
    progress loop close the retakes it answers and open the ones it calls for."""
    session.finished_at = datetime.utcnow()
    answers = session.answers or {}
    if not answers:
        return None, None
    by_cat: dict[str, list[int]] = {}
    for pos, q in enumerate(_questions(db, session)):
        if str(pos) not in answers:
            continue
        pair = by_cat.setdefault(q.category, [0, 0])
        pair[0] += int(answers[str(pos)] == q.correct_index)
        pair[1] += 1
    right = sum(p[0] for p in by_cat.values())
    total = sum(p[1] for p in by_cat.values())
    attempt = PracticeAttempt(
        student_id=session.student_id, college_id=session.college_id, kind=EXAM,
        job_role=session.job_role, company_id=session.company_id,
        score=round(right / total * 100, 1),
        detail={"by_category": by_cat, "marked": SERVER_MARKED, "session_id": session.id,
                "paper_key": session.paper_key,
                "answered": total, "questions": len(session.question_ids)},
    )
    db.add(attempt)
    db.flush()
    session.attempt_id = attempt.id

    student = db.get(Student, session.student_id)
    loop = progress.after_exam(db, student, attempt, session.paper_key)
    progress.snapshot(db, student, readiness.for_targets(db, student))
    return attempt, loop


def result_of(attempt: Optional[PracticeAttempt]) -> Optional[dict]:
    if attempt is None:
        return None
    return {"attempt_id": attempt.id, "score": attempt.score,
            "by_category": (attempt.detail or {}).get("by_category", {})}


def view(db: Session, session: ExamSession) -> dict:
    """The paper as the student may see it: an answer only where they have
    already given theirs."""
    answers = session.answers or {}
    questions = []
    for pos, q in enumerate(_questions(db, session)):
        item = {"position": pos, "category": q.category, "question": q.question, "options": q.options}
        if str(pos) in answers:
            item.update(chosen=answers[str(pos)], correct_index=q.correct_index,
                        explanation=q.explanation)
        questions.append(item)
    return {"session_id": session.id, "job_role": session.job_role, "company_id": session.company_id,
            "questions": questions, "finished": session.finished_at is not None}
