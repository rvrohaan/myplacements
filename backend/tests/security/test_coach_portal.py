"""The placement coach: it works for the signed-in student, and only for them.

The AI seam (services.coach_ai) is stubbed throughout - these tests are about
what the routes do with an answer, who may ask, and what is never shared.
"""

from datetime import date, timedelta

import pytest

from app.models.coach import PrepKit, PrepPlan
from app.models.drive import DriveParticipant, DriveStatus, ParticipantStatus
from app.routers import coach as coach_router
from app.services import coach_ai
from tests import factories


def _plan(days=30, **_):
    return {"title": "Plan", "summary": "s", "days": [
        {"day": d, "focus": f"Day {d}", "tasks": [
            {"id": f"d{d}t1", "area": "aptitude", "title": "Quant", "detail": "", "minutes": 15},
            {"id": f"d{d}t2", "area": "coding", "title": "Arrays", "detail": "", "minutes": 30},
        ]} for d in range(1, days + 1)]}


@pytest.fixture
def ai(monkeypatch):
    calls = {"plan": 0, "kit": 0, "eval": 0, "recommend": 0, "diagnose": 0}

    def plan(student, *, role, readiness, days=30, minutes_per_day=45, context=""):
        calls["plan"] += 1
        return _plan(days)

    def kit(**_):
        calls["kit"] += 1
        return {"company_profile": "Acme builds things", "stages": [], "hr_questions": ["Why us?"]}

    def evaluate(**_):
        calls["eval"] += 1
        return {"scores": {"content": 7, "clarity": 8, "confidence": 6, "examples": 5, "technical": 7},
                "overall": 66, "strengths": ["clear"], "improvements": ["add numbers"], "better_answer": "..."}

    def recommend(student):
        calls["recommend"] += 1
        return [{"role": "Data Analyst", "required_skills": ["SQL", "Excel"]}]

    def diagnose(student, **_):
        calls["diagnose"] += 1
        return {"probable_reasons": ["DSA"], "competencies": ["Arrays"], "resources": []}

    monkeypatch.setattr(coach_ai, "build_prep_plan", plan)
    monkeypatch.setattr(coach_ai, "build_prep_kit", kit)
    monkeypatch.setattr(coach_ai, "evaluate_answer", evaluate)
    monkeypatch.setattr(coach_ai, "recommend_careers", recommend)
    monkeypatch.setattr(coach_ai, "diagnose_rejection", diagnose)
    return calls


# --- career goals and readiness -------------------------------------------


def test_a_student_sets_targets_and_gets_role_readiness(make_client, auth, rit):
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.put("/api/portal/me/career", headers=h, json={
        "targets": [{"role": "Software Developer"}, {"role": "Data Analyst", "skills": ["SQL", "Excel"]}],
        "career_goal": "Product company SDE", "expected_ctc": 8,
    })
    assert r.status_code == 200, r.text
    assert [t["role"] for t in r.json()["targets"]] == ["Software Developer", "Data Analyst"]

    roles = c.get("/api/portal/me/readiness", headers=h).json()["roles"]
    assert [x["role"] for x in roles] == ["Software Developer", "Data Analyst"]
    assert all(len(x["components"]) == 7 for x in roles)
    assert roles[1]["requirements_source"] == "your target role"


def test_career_goals_cannot_touch_the_college_record(make_client, auth, db, rit):
    """Extra fields are ignored: CGPA is the college's figure, not the student's."""
    c = make_client("rit")
    c.put("/api/portal/me/career", headers=auth(rit.student.user), json={"cgpa": 10, "interests": "ML"})
    db.refresh(rit.student)
    assert rit.student.cgpa == 8.0
    assert rit.student.interests == "ML"


def test_at_most_three_targets(make_client, auth, rit):
    r = make_client("rit").put("/api/portal/me/career", headers=auth(rit.student.user),
                               json={"targets": [{"role": f"Role {i}"} for i in range(4)]})
    assert r.status_code == 400


def test_recommendations_are_cached_and_capped(make_client, auth, rit, ai, gold):
    c, h = make_client("rit"), auth(rit.student.user)
    for _ in range(coach_router.MAX_RECOMMENDATIONS_PER_DAY):
        assert c.post("/api/portal/me/career/recommend", headers=h).status_code == 200
    assert c.post("/api/portal/me/career/recommend", headers=h).status_code == 429
    assert c.get("/api/portal/me/career", headers=h).json()["recommendations"][0]["role"] == "Data Analyst"
    assert ai["recommend"] == coach_router.MAX_RECOMMENDATIONS_PER_DAY


def test_no_api_key_is_a_clear_503_not_a_crash(make_client, auth, rit):
    r = make_client("rit").post("/api/portal/me/career/recommend", headers=auth(rit.student.user))
    assert r.status_code == 503
    assert "not configured" in r.json()["detail"]


# --- practice evidence ------------------------------------------------------


# A finished mock exam feeding aptitude is covered in test_question_bank.py,
# now that exams are marked on the server.


def test_an_evaluated_answer_is_stored_as_evidence(make_client, auth, rit, ai):
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post("/api/portal/me/practice/interview/evaluate", headers=h, json={
        "question": "Tell me about yourself", "answer": "I am a CSE student who built three projects.",
        "job_role": "Software Developer", "company_id": rit.company.id,
    })
    assert r.status_code == 200 and r.json()["overall"] == 66
    history = c.get("/api/portal/me/practice/history", headers=h).json()
    assert history[0]["kind"] == "interview" and history[0]["question"] == "Tell me about yourself"


# --- plans and the daily coach ----------------------------------------------


def test_plan_needs_a_target_role(make_client, auth, rit, ai):
    r = make_client("rit").post("/api/portal/me/plan", headers=auth(rit.student.user), json={})
    assert r.status_code == 400
    assert ai["plan"] == 0


def test_plan_today_and_streak(make_client, auth, db, rit, ai):
    c, h = make_client("rit"), auth(rit.student.user)
    plan = c.post("/api/portal/me/plan", headers=h, json={"role": "Software Developer"}).json()
    assert plan["day_number"] == 1 and plan["progress"] == {"done": 0, "total": 60}

    today = c.get("/api/portal/me/today", headers=h).json()
    assert [t["id"] for t in today["tasks"]] == ["d1t1", "d1t2"]
    assert today["streak"] == 0

    r = c.put(f"/api/portal/me/plans/{plan['id']}/tasks/d1t1", headers=h, json={"done": True})
    assert r.json()["progress"]["done"] == 1
    today = c.get("/api/portal/me/today", headers=h).json()
    assert today["streak"] == 1 and today["tasks"][0]["done"] is True

    assert c.put(f"/api/portal/me/plans/{plan['id']}/tasks/nope", headers=h, json={"done": True}).status_code == 404


def test_a_new_roadmap_archives_the_old_one(make_client, auth, db, rit, ai, gold):
    c, h = make_client("rit"), auth(rit.student.user)
    first = c.post("/api/portal/me/plan", headers=h, json={"role": "Software Developer"}).json()
    second = c.post("/api/portal/me/plan", headers=h, json={"role": "Data Analyst"}).json()
    assert c.get("/api/portal/me/plan", headers=h).json()["roadmap"]["id"] == second["id"]
    assert db.get(PrepPlan, first["id"]).is_active is False


def test_plan_generation_is_capped_per_day(make_client, auth, rit, ai, gold):
    c, h = make_client("rit"), auth(rit.student.user)
    for _ in range(coach_router.MAX_PLANS_PER_DAY):
        c.post("/api/portal/me/plan", headers=h, json={"role": "Software Developer"})
    assert c.post("/api/portal/me/plan", headers=h, json={"role": "Software Developer"}).status_code == 429


def test_a_finished_plan_drops_out_of_today(make_client, auth, db, rit, ai):
    c, h = make_client("rit"), auth(rit.student.user)
    plan = c.post("/api/portal/me/plan", headers=h, json={"role": "Software Developer"}).json()
    row = db.get(PrepPlan, plan["id"])
    row.start_date = date.today() - timedelta(days=40)
    db.commit()
    assert c.get("/api/portal/me/today", headers=h).json()["tasks"] == []


def test_a_student_cannot_touch_another_students_plan(make_client, auth, db, rit, ai):
    c = make_client("rit")
    plan = c.post("/api/portal/me/plan", headers=auth(rit.student.user), json={"role": "Software Developer"}).json()
    classmate = factories.make_student(db, college=rit.college, roll_number="rit-002")
    h2 = auth(classmate.user)
    assert c.put(f"/api/portal/me/plans/{plan['id']}/tasks/d1t1", headers=h2, json={"done": True}).status_code == 404
    assert c.delete(f"/api/portal/me/plans/{plan['id']}", headers=h2).status_code == 404


# --- prep kits ----------------------------------------------------------------


def test_a_kit_is_generated_once_and_shared(make_client, auth, db, rit, ai):
    rit.drive.status = DriveStatus.UPCOMING
    db.commit()
    c = make_client("rit")
    url = f"/api/portal/me/drives/{rit.drive.id}/kit"
    assert c.get(url, headers=auth(rit.student.user)).json()["kit"] is None
    assert c.post(url, headers=auth(rit.student.user)).json()["kit"]["company_profile"] == "Acme builds things"

    classmate = factories.make_student(db, college=rit.college, roll_number="rit-002")
    out = c.post(url, headers=auth(classmate.user)).json()
    assert out["kit"]["hr_questions"] == ["Why us?"]
    assert ai["kit"] == 1
    assert db.query(PrepKit).count() == 1
    # Personal parts are per student, never stored in the shared kit.
    assert {e["label"] for e in out["eligibility"]} >= {"Resume uploaded"}
    assert "role" in out["readiness"]


def test_another_colleges_drive_kit_is_not_found(make_client, auth, rit, bmsce, ai):
    r = make_client("rit").post(f"/api/portal/me/drives/{bmsce.drive.id}/kit", headers=auth(rit.student.user))
    assert r.status_code == 404
    assert ai["kit"] == 0


def test_staff_cannot_use_the_coach(make_client, auth, rit):
    for path in ("/api/portal/me/career", "/api/portal/me/readiness", "/api/portal/me/today", "/api/portal/me/applications"):
        assert make_client("rit").get(path, headers=auth(rit.officer_user)).status_code in (403, 404)


# --- applications and recovery -------------------------------------------------


def _apply(db, drive, student, status):
    p = DriveParticipant(drive_id=drive.id, student_id=student.id, status=status, rejection_reason="Weak DSA")
    db.add(p)
    db.commit()
    return p


def test_the_tracker_shows_stage_and_outcome(make_client, auth, db, rit):
    _apply(db, rit.drive, rit.student, ParticipantStatus.SHORTLISTED)
    out = make_client("rit").get("/api/portal/me/applications", headers=auth(rit.student.user)).json()
    assert out["stages"] == ["Applied", "Shortlisted", "Assessment", "Interview", "Offer"]
    assert out["applications"][0]["stage"] == "Shortlisted"
    assert out["counts"]["Shortlisted"] == 1


def test_a_recovery_plan_after_rejection(make_client, auth, db, rit, ai):
    from datetime import datetime

    p = _apply(db, rit.drive, rit.student, ParticipantStatus.REJECTED)
    # An upcoming drive they are eligible for, so "next drives" is not empty -
    # its date has to survive the trip into a JSON column.
    nxt = factories.make_drive(db, college=rit.college, status=DriveStatus.UPCOMING,
                               job_role="Data Analyst", drive_date=datetime(2026, 11, 1, 10, 0))
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"/api/portal/me/applications/{p.id}/recovery", headers=h)
    assert r.status_code == 201, r.text
    plan = r.json()
    assert plan["kind"] == "recovery" and len(plan["days"]) == 7
    assert plan["extra"]["probable_reasons"] == ["DSA"]
    assert plan["extra"]["next_drives"][0]["drive_id"] == nxt.id
    assert plan["extra"]["next_drives"][0]["drive_date"].startswith("2026-11-01")
    # Asking again returns the same plan rather than paying twice.
    assert c.post(f"/api/portal/me/applications/{p.id}/recovery", headers=h).json()["id"] == plan["id"]
    assert ai["diagnose"] == 1
    # Recovery tasks lead the daily coach.
    c.post("/api/portal/me/plan", headers=h, json={"role": "Software Developer"})
    assert c.get("/api/portal/me/today", headers=h).json()["tasks"][0]["plan_kind"] == "recovery"


def test_no_recovery_plan_for_a_live_application(make_client, auth, db, rit, ai):
    p = _apply(db, rit.drive, rit.student, ParticipantStatus.SHORTLISTED)
    r = make_client("rit").post(f"/api/portal/me/applications/{p.id}/recovery", headers=auth(rit.student.user))
    assert r.status_code == 400


def test_a_student_cannot_recover_someone_elses_application(make_client, auth, db, rit, ai):
    classmate = factories.make_student(db, college=rit.college, roll_number="rit-002")
    p = _apply(db, rit.drive, classmate, ParticipantStatus.REJECTED)
    r = make_client("rit").post(f"/api/portal/me/applications/{p.id}/recovery", headers=auth(rit.student.user))
    assert r.status_code == 404
