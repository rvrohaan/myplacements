"""Free, Premium and Gold.

The allowance must hold, a failed AI answer must not cost a use, a college's
plan must reach its students and nobody else's, only the platform owner can
hand plans out - and a plan must never buy a place in a recruiter's list.
"""

from datetime import date, timedelta

from app.models.coach import CoachUsage
from app.models.entitlement import GOLD, PREMIUM, PlanGrant
from app.services import coach_ai, entitlements
from app.services.coach_ai import CoachUnavailable
from tests import factories

QSETS = "/api/portal/me/practice/interview/questions"
BODY = {"job_role": "Software Developer"}


def _stub_questions(monkeypatch, fail=False):
    def questions(student, **_):
        if fail:
            raise CoachUnavailable("The AI coach could not be reached. Please try again.")
        return [{"question": "Tell me about yourself", "answer": "..."}]

    monkeypatch.setattr(coach_ai, "interview_questions", questions)


def test_free_gets_one_mock_interview_a_month(make_client, auth, rit, monkeypatch):
    _stub_questions(monkeypatch)
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.post(QSETS, headers=h, json=BODY).status_code == 200
    r = c.post(QSETS, headers=h, json=BODY)
    assert r.status_code == 402
    assert "Free plan" in r.json()["detail"] and "Premium includes 3 a month" in r.json()["detail"]
    assert "this month's mock interview question sets" in r.json()["detail"]


def test_the_message_keeps_ai_in_capitals(db, rit):
    import pytest

    entitlements.count(db, rit.student, "resume_review")
    with pytest.raises(entitlements.QuotaExceeded, match="this month's AI resume reviews"):
        entitlements.check(db, rit.student, "resume_review")


def test_a_failed_answer_does_not_cost_a_use(make_client, auth, db, rit, monkeypatch):
    _stub_questions(monkeypatch, fail=True)
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.post(QSETS, headers=h, json=BODY).status_code == 503
    assert entitlements.used_this_month(db, rit.student, "mock_interview") == 0
    _stub_questions(monkeypatch)
    assert c.post(QSETS, headers=h, json=BODY).status_code == 200


def test_last_months_use_does_not_count(db, rit):
    db.add(CoachUsage(student_id=rit.student.id, kind="mock_interview", count=1,
                      day=date.today().replace(day=1) - timedelta(days=1)))
    db.commit()
    entitlements.check(db, rit.student, "mock_interview")  # does not raise


def test_a_college_plan_reaches_its_students_only(make_client, auth, db, rit, bmsce, platform_admin):
    admin = make_client("admin")
    r = admin.post("/api/entitlements/grants", headers=auth(platform_admin),
                   json={"plan": "premium", "college_id": rit.college.id, "months": 12})
    assert r.status_code == 201, r.text
    mine = make_client("rit").get("/api/portal/me/subscription", headers=auth(rit.student.user)).json()
    assert (mine["plan"], mine["source"]) == (PREMIUM, "college")
    assert next(f for f in mine["features"] if f["key"] == "mock_interview")["limit"] == 3
    other = make_client("bmsce").get("/api/portal/me/subscription", headers=auth(bmsce.student.user)).json()
    assert other["plan"] == "free"


def test_the_better_plan_wins_and_revoking_ends_it(make_client, auth, db, rit, platform_admin):
    admin = make_client("admin")
    admin.post("/api/entitlements/grants", headers=auth(platform_admin),
               json={"plan": "premium", "college_id": rit.college.id})
    personal = admin.post("/api/entitlements/grants", headers=auth(platform_admin),
                          json={"plan": "gold", "college_id": rit.college.id,
                                "roll_number": rit.student.roll_number, "months": 1}).json()
    assert personal["scope"] == "student"
    assert entitlements.plan_of(db, rit.student) == {
        "plan": GOLD, "source": "personal", "ends_on": personal["ends_on"]}
    assert admin.delete(f"/api/entitlements/grants/{personal['id']}", headers=auth(platform_admin)).status_code == 204
    db.expire_all()
    assert entitlements.plan_of(db, rit.student)["plan"] == PREMIUM
    # Revoked, not deleted: the history stays.
    assert db.get(PlanGrant, personal["id"]).revoked_at is not None


def test_an_expired_grant_is_free_again(db, rit):
    db.add(PlanGrant(student_id=rit.student.id, plan=GOLD, starts_on=date(2020, 1, 1), ends_on=date(2020, 12, 31)))
    db.commit()
    assert entitlements.plan_of(db, rit.student)["plan"] == "free"


def test_a_student_with_no_college_can_hold_a_plan(db, rit):
    rit.student.college_id = None
    db.add(PlanGrant(student_id=rit.student.id, plan=PREMIUM, starts_on=date.today()))
    db.commit()
    assert entitlements.plan_of(db, rit.student)["plan"] == PREMIUM


def test_only_the_platform_owner_grants_plans(make_client, auth, rit):
    c = make_client("rit")
    body = {"plan": "gold", "college_id": rit.college.id}
    for user in (rit.head, rit.principal, rit.officer_user, rit.student.user):
        assert c.post("/api/entitlements/grants", headers=auth(user), json=body).status_code == 403
        assert c.get("/api/entitlements/grants", headers=auth(user)).status_code == 403


def test_a_grant_needs_a_real_target(make_client, auth, rit, platform_admin):
    admin = make_client("admin")
    h = auth(platform_admin)
    assert admin.post("/api/entitlements/grants", headers=h, json={"plan": "gold"}).status_code == 422
    assert admin.post("/api/entitlements/grants", headers=h,
                      json={"plan": "gold", "college_id": rit.college.id, "roll_number": "nobody"}).status_code == 404
    assert admin.post("/api/entitlements/grants", headers=h,
                      json={"plan": "free", "college_id": rit.college.id}).status_code == 422


def test_gold_buys_no_place_in_the_recruiters_list(db, rit):
    from app.services import recruiting

    other = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    before = [c["student_id"] for c in recruiting.candidates(db, rit.drive)[0]]
    # Both on the list, or the comparison below would prove nothing.
    assert {rit.student.id, other.id} <= set(before)
    db.add(PlanGrant(student_id=other.id, plan=GOLD, starts_on=date.today()))
    db.commit()
    after = [c["student_id"] for c in recruiting.candidates(db, rit.drive)[0]]
    assert before == after
