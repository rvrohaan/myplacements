"""Server-marked mock exams and the question bank behind them.

The point of the change is that an exam score is now evidence, so most of this
is about what a student must not be able to do: see an answer before giving
theirs, change an answer, answer someone else's paper, or wipe a bad start by
walking away from it. The rest is that the bank actually saves AI calls.
"""

import pytest

from app.models.coach import PracticeAttempt
from app.models.question_bank import ExamQuestion, ExamSession
from app.services import ai_service, question_bank
from tests import factories


def _items(n=15, tag="q"):
    cats = ["Quantitative Aptitude", "Logical Reasoning", "Verbal Ability"]
    return [{"category": cats[i % 3], "question": f"{tag} question {i}?",
             "options": ["a", "b", "c", "d"], "correct_index": i % 4,
             "explanation": f"because {i}"} for i in range(n)]


@pytest.fixture
def gen(monkeypatch):
    calls = {"n": 0}

    async def generate(job_role, company_name, domain):
        calls["n"] += 1
        return _items(tag=f"batch{calls['n']}")

    monkeypatch.setattr(ai_service, "generate_exam_questions", generate)
    return calls


def _start(c, h, **body):
    r = c.post("/api/portal/me/practice/exam", headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _answer(c, h, paper, position, choice):
    return c.post(f"/api/portal/me/practice/exam/{paper['session_id']}/answer", headers=h,
                  json={"position": position, "choice": choice})


def _right(db, paper, position):
    sid = paper["session_id"]
    qid = db.get(ExamSession, sid).question_ids[position]
    return db.get(ExamQuestion, qid).correct_index


def test_a_paper_comes_without_its_answers(make_client, auth, rit, gen):
    paper = _start(make_client("rit"), auth(rit.student.user))
    assert len(paper["questions"]) == 15
    for q in paper["questions"]:
        assert "correct_index" not in q and "explanation" not in q


def test_an_answer_is_marked_then_revealed_and_locked(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    paper = _start(c, h)
    right = _right(db, paper, 0)
    r = _answer(c, h, paper, 0, right)
    assert r.status_code == 200
    assert r.json()["correct"] is True and r.json()["correct_index"] == right
    assert r.json()["explanation"]
    # Once given, an answer cannot be changed.
    assert _answer(c, h, paper, 0, (right + 1) % 4).status_code == 409


def test_finishing_records_a_server_marked_attempt(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    paper = _start(c, h)
    for i in range(15):
        right = _right(db, paper, i)
        r = _answer(c, h, paper, i, right if i < 12 else (right + 1) % 4)
    result = r.json()["result"]
    assert result["score"] == 80.0
    attempt = db.get(PracticeAttempt, result["attempt_id"])
    assert attempt.detail["marked"] == "server"

    out = c.get("/api/portal/me/readiness", headers=h, params={"role": "Software Developer"}).json()["roles"][0]
    assert next(x for x in out["components"] if x["key"] == "aptitude")["score"] == 80
    passport = c.get("/api/portal/me/passport", headers=h).json()["preview"]
    assert passport["mock_exams"]["papers"] == 1 and passport["mock_exams"]["average"] == 80


def test_the_browser_can_no_longer_report_its_own_score(make_client, auth, rit, gen):
    # The old shape: a list of {category, correct} the browser had marked itself.
    r = make_client("rit").post("/api/portal/me/practice/exam", headers=auth(rit.student.user),
                                json={"answers": [{"category": "Quant", "correct": True}] * 5})
    # Accepted only as a request for a new paper - nothing is recorded from it.
    assert r.status_code == 201 and "questions" in r.json()
    assert make_client("rit").post("/api/portal/me/exam-prep", headers=auth(rit.student.user),
                                   json={}).status_code in (404, 405)


def test_walking_away_after_a_bad_start_still_counts(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    first = _start(c, h)
    for i in range(3):
        _answer(c, h, first, i, (_right(db, first, i) + 1) % 4)
    _start(c, h)  # a new paper, leaving the first one part-done
    abandoned = db.get(ExamSession, first["session_id"])
    assert abandoned.finished_at is not None
    attempt = db.get(PracticeAttempt, abandoned.attempt_id)
    assert attempt.score == 0.0 and attempt.detail["answered"] == 3


def test_a_reload_resumes_the_same_paper(make_client, auth, db, rit, gen):
    c, h = make_client("rit"), auth(rit.student.user)
    paper = _start(c, h)
    _answer(c, h, paper, 0, 1)
    current = c.get("/api/portal/me/practice/exam/current", headers=h).json()
    assert current["session_id"] == paper["session_id"]
    assert current["questions"][0]["chosen"] == 1 and "correct_index" in current["questions"][0]
    assert "correct_index" not in current["questions"][1]


def test_another_student_cannot_answer_my_paper(make_client, auth, db, rit, gen):
    other = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    c = make_client("rit")
    paper = _start(c, auth(rit.student.user))
    assert _answer(c, auth(other.user), paper, 0, 0).status_code == 404


def test_the_bank_saves_generations_across_students(make_client, auth, db, rit, bmsce, gen):
    _start(make_client("rit"), auth(rit.student.user))
    assert gen["n"] == 1
    # A student at another college asking for the same general paper is served
    # from the bank: questions hold nothing that belongs to a college.
    _start(make_client("bmsce"), auth(bmsce.student.user))
    assert gen["n"] == 1
    # The same student again has seen all 15, so a fresh batch is generated -
    # and they never get a question twice.
    first = db.query(ExamSession).filter_by(student_id=rit.student.id).one().question_ids
    second = _start(make_client("rit"), auth(rit.student.user))
    assert gen["n"] == 2
    assert not set(first) & set(db.get(ExamSession, second["session_id"]).question_ids)


def test_regenerated_duplicates_are_not_stored_twice(db):
    key = question_bank.paper_key(None, None)
    assert question_bank.store(db, key, _items(), company_label=None, job_role=None) == 15
    assert question_bank.store(db, key, _items(), company_label=None, job_role=None) == 0


def test_a_failed_generation_is_a_clear_503(make_client, auth, rit, monkeypatch):
    async def broken(*_):
        raise RuntimeError("no key")

    monkeypatch.setattr(ai_service, "generate_exam_questions", broken)
    r = make_client("rit").post("/api/portal/me/practice/exam", headers=auth(rit.student.user), json={})
    assert r.status_code == 503 and "try again" in r.json()["detail"].lower()


def test_a_paper_keeps_the_category_mix():
    import random

    pool = [ExamQuestion(id=i, category=c, question=f"{c}{i}") for i, c in
            enumerate(["Quant"] * 30 + ["Logic"] * 3 + ["Verbal"] * 3)]
    picked = question_bank._pick(pool, 15, random.Random(1))
    cats = [q.category for q in picked]
    assert cats.count("Logic") == 3 and cats.count("Verbal") == 3 and len(picked) == 15
