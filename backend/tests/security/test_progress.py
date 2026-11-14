"""The diagnose -> reassess loop and the readiness trend.

A weak section must book a retake, the retake must close with a before and
after, a still-weak retake must book the next one, and a rejection's recovery
plan must end in a scheduled retest. Nobody else may see any of it.
"""

from datetime import date, timedelta

import pytest

from app.models.drive import DriveParticipant, ParticipantStatus
from app.models.progress import ReadinessSnapshot, Reassessment
from app.models.question_bank import ExamQuestion, ExamSession
from app.services import ai_service, coach_ai, progress
from tests import factories

CATS = ["Quantitative Aptitude", "Logical Reasoning", "Verbal Ability"]


@pytest.fixture
def gen(monkeypatch):
    calls = {"n": 0}

    async def generate(job_role, company_name, domain):
        calls["n"] += 1
        return [{"category": CATS[i % 3], "question": f"b{calls['n']} q{i}?", "options": ["a", "b", "c", "d"],
                 "correct_index": 0, "explanation": "x"} for i in range(15)]

    monkeypatch.setattr(ai_service, "generate_exam_questions", generate)
    return calls


def _sit(c, h, db, *, wrong_in=(), company_id=None, job_role=None):
    """Sit a whole paper, answering every question in the ``wrong_in``
    sections wrongly and the rest rightly. Returns the final answer's body."""
    body = {"company_id": company_id, "job_role": job_role}
    paper = c.post("/api/portal/me/practice/exam", headers=h, json=body).json()
    session = db.get(ExamSession, paper["session_id"])
    last = None
    for pos, qid in enumerate(session.question_ids):
        q = db.get(ExamQuestion, qid)
        choice = q.correct_index if q.category not in wrong_in else (q.correct_index + 1) % 4
        last = c.post(f"/api/portal/me/practice/exam/{paper['session_id']}/answer", headers=h,
                      json={"position": pos, "choice": choice}).json()
    return last


def test_a_weak_section_books_a_retake(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    out = _sit(c, h, db, wrong_in={"Logical Reasoning"})
    opened = out["result"]["reassessments"]["opened"]
    assert [r["topic"] for r in opened] == ["Logical Reasoning"]
    assert opened[0]["baseline"] == 0.0
    assert opened[0]["due_on"] == (date.today() + timedelta(days=7)).isoformat()


def test_the_retake_closes_with_before_and_after(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    _sit(c, h, db, wrong_in={"Logical Reasoning"})
    out = _sit(c, h, db)  # all right this time
    closed = out["result"]["reassessments"]["closed"]
    assert closed[0]["topic"] == "Logical Reasoning"
    assert (closed[0]["baseline"], closed[0]["result"], closed[0]["change"]) == (0.0, 100.0, 100.0)
    assert out["result"]["reassessments"]["opened"] == []

    view = c.get("/api/portal/me/progress", headers=h).json()
    assert view["reassessments"]["open"] == []
    assert view["reassessments"]["done"][0]["change"] == 100.0
    logic = next(s for s in view["sections"] if s["topic"] == "Logical Reasoning")
    assert [p["pct"] for p in logic["points"]] == [0.0, 100.0]


def test_a_retake_still_weak_books_the_next_one(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    _sit(c, h, db, wrong_in={"Verbal Ability"})
    out = _sit(c, h, db, wrong_in={"Verbal Ability"})
    loop = out["result"]["reassessments"]
    assert [r["topic"] for r in loop["closed"]] == ["Verbal Ability"]
    assert [r["topic"] for r in loop["opened"]] == ["Verbal Ability"]
    assert db.query(Reassessment).filter_by(student_id=rit.student.id, status="open").count() == 1


def test_a_different_paper_does_not_close_the_retake(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    _sit(c, h, db, wrong_in={"Logical Reasoning"})
    _sit(c, h, db, company_id=rit.company.id)  # another company's paper
    assert db.query(Reassessment).filter_by(student_id=rit.student.id, status="open").count() == 1


def test_overdue_shows_and_the_daily_coach_nudges(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    _sit(c, h, db, wrong_in={"Logical Reasoning"})
    r = db.query(Reassessment).filter_by(student_id=rit.student.id).one()
    r.due_on = date.today() - timedelta(days=1)
    db.commit()
    assert c.get("/api/portal/me/progress", headers=h).json()["reassessments"]["open"][0]["overdue"] is True
    due = c.get("/api/portal/me/today", headers=h).json()["reassessments_due"]
    assert [d["topic"] for d in due] == ["Logical Reasoning"]


def test_a_recovery_plan_books_the_company_retest(make_client, auth, db, rit, monkeypatch):
    monkeypatch.setattr(coach_ai, "diagnose_rejection",
                        lambda student, **_: {"probable_reasons": ["DSA"], "competencies": ["Arrays"], "resources": []})
    monkeypatch.setattr(coach_ai, "build_prep_plan", lambda student, **_: {
        "summary": "s", "days": [{"day": d, "focus": "f", "tasks": []} for d in range(1, 8)]})
    p = DriveParticipant(drive_id=rit.drive.id, student_id=rit.student.id, status=ParticipantStatus.REJECTED)
    db.add(p)
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    resp = c.post(f"/api/portal/me/applications/{p.id}/recovery", headers=h)
    assert resp.status_code == 201, resp.text
    plan = resp.json()
    r = db.query(Reassessment).filter_by(student_id=rit.student.id).one()
    assert (r.kind, r.topic, r.plan_id, r.company_id) == ("recovery", "Overall", plan["id"], rit.company.id)
    assert r.due_on == date.fromisoformat(plan["start_date"]) + timedelta(days=6)
    # Asking for the plan again does not book a second retest.
    c.post(f"/api/portal/me/applications/{p.id}/recovery", headers=h)
    assert db.query(Reassessment).filter_by(student_id=rit.student.id).count() == 1


def test_readiness_is_snapshotted_once_a_day(make_client, auth, db, rit):
    rit.student.career_targets = [{"role": "Software Developer", "skills": []}]
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    c.get("/api/portal/me/readiness", headers=h)
    c.get("/api/portal/me/readiness", headers=h)
    rows = db.query(ReadinessSnapshot).filter_by(student_id=rit.student.id).all()
    assert len(rows) == 1 and rows[0].role == "Software Developer"
    # An ad hoc "how ready am I for X?" is a question, not a goal: not kept.
    c.get("/api/portal/me/readiness", headers=h, params={"role": "Data Analyst"})
    assert db.query(ReadinessSnapshot).filter_by(student_id=rit.student.id).count() == 1
    trend = c.get("/api/portal/me/progress", headers=h).json()["roles"]
    assert trend[0]["role"] == "Software Developer" and len(trend[0]["points"]) == 1


def test_progress_is_the_students_own(make_client, auth, db, rit, gen):
    other = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    c = make_client("rit")
    _sit(c, auth(rit.student.user), db, wrong_in={"Logical Reasoning"})
    mine = c.get("/api/portal/me/progress", headers=auth(other.user)).json()
    assert mine["reassessments"]["open"] == [] and mine["sections"] == []
    assert c.get("/api/portal/me/progress", headers=auth(rit.coordinator)).status_code == 403


def test_one_wrong_answer_is_not_a_diagnosis(db, rit):
    from app.models.coach import PracticeAttempt

    a = PracticeAttempt(student_id=rit.student.id, kind="exam", score=50,
                        detail={"by_category": {"Logical Reasoning": [0, 1], "Verbal Ability": [1, 1]}})
    db.add(a)
    db.flush()
    assert progress.after_exam(db, rit.student, a, "general|general")["opened"] == []
