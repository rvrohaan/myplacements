"""Placement passport, offer comparison and the staff readiness view.

The passport is the one coach surface readable with no account, so most of
this file is about what it must not do: outlive revocation, cross a tenant, or
show what the student chose to hide.
"""

from datetime import datetime

from app.models.coach import EXAM, INTERVIEW, PracticeAttempt
from app.models.offer import Offer, OfferStatus
from app.models.student import PlacementStatus
from app.models.user import UserRole
from app.services import skills
from tests import factories


def _share(client, auth, student):
    r = client.post("/api/portal/me/passport", headers=auth(student.user))
    assert r.status_code == 200, r.text
    return r.json()["token"]


# --- passport ---------------------------------------------------------------


def test_off_until_the_student_shares_it(make_client, auth, rit):
    me = make_client("rit").get("/api/portal/me/passport", headers=auth(rit.student.user)).json()
    assert me["enabled"] is False and me["token"] is None
    assert me["preview"]["branch"] == "CSE"


def test_a_shared_passport_opens_without_an_account(make_client, auth, db, rit):
    rit.student.github_url = "https://github.com/x"
    skills.record(db, rit.student, "Python", source="student")
    db.commit()
    c = make_client("rit")
    token = _share(c, auth, rit.student)

    r = c.get(f"/api/passport/{token}")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["skills"] == [{"label": "Python", "level": "self", "evidence": None}]
    assert body["links"] == {"github": "https://github.com/x"}
    assert "roll_number" not in body and "risk_category" not in body
    me = c.get("/api/portal/me/passport", headers=auth(rit.student.user)).json()
    assert me["views"] == 1


def test_rotating_kills_the_old_link(make_client, auth, rit):
    c = make_client("rit")
    old = _share(c, auth, rit.student)
    new = _share(c, auth, rit.student)
    assert old != new
    assert c.get(f"/api/passport/{old}").status_code == 404
    assert c.get(f"/api/passport/{new}").status_code == 200


def test_turning_it_off_kills_the_link(make_client, auth, rit):
    c = make_client("rit")
    token = _share(c, auth, rit.student)
    c.delete("/api/portal/me/passport", headers=auth(rit.student.user))
    assert c.get(f"/api/passport/{token}").status_code == 404


def test_a_token_does_not_work_on_another_colleges_host(make_client, auth, rit, bmsce):
    token = _share(make_client("rit"), auth, rit.student)
    assert make_client("bmsce").get(f"/api/passport/{token}").status_code == 404
    assert make_client().get(f"/api/passport/{token}").status_code == 404


def test_privacy_settings_are_respected(make_client, auth, db, rit):
    rit.student.linkedin_url = "https://linkedin.com/in/x"
    rit.student.resume_url = "/api/uploads/resumes/x.pdf"
    db.commit()
    c = make_client("rit")
    token = _share(c, auth, rit.student)
    c.put("/api/portal/me/passport/settings", headers=auth(rit.student.user),
          json={"show_cgpa": False, "show_links": False, "show_resume": True})
    body = c.get(f"/api/passport/{token}").json()
    assert body["academics"] is None
    assert body["links"] == {"resume": "/api/uploads/resumes/x.pdf"}


def test_self_marked_exams_never_reach_the_passport(make_client, auth, db, rit):
    """Exams are marked in the student's own browser; the passport shows only
    what someone other than the student scored."""
    db.add(PracticeAttempt(student_id=rit.student.id, kind=EXAM, score=100, detail={}))
    db.add(PracticeAttempt(student_id=rit.student.id, kind=INTERVIEW, score=64, detail={}))
    db.commit()
    c = make_client("rit")
    body = c.get(f"/api/passport/{_share(c, auth, rit.student)}").json()
    assert body["interview_practice"]["answers"] == 1
    assert body["interview_practice"]["average"] == 64
    assert "100" not in str(body)


def test_training_backed_skills_read_as_verified(make_client, auth, db, rit):
    module = factories.make_module(db, college=rit.college, skills="SQL", name="DB Bootcamp")
    factories.enrol(db, student=rit.student, module=module, status="completed", attendance_percent=92)
    skills.sync_training_skills(db, rit.student)
    db.commit()
    c = make_client("rit")
    body = c.get(f"/api/passport/{_share(c, auth, rit.student)}").json()
    sql = next(s for s in body["skills"] if s["label"] == "SQL")
    assert sql["level"] == "verified" and "DB Bootcamp" in sql["evidence"]
    assert body["training"][0]["module"] == "DB Bootcamp"
    assert body["training_attendance"] == 92


# --- offers -----------------------------------------------------------------


def test_offers_side_by_side(make_client, auth, db, rit):
    rit.student.expected_ctc = 6
    rit.student.location_preference = "Bengaluru, Pune"
    other = factories.make_company(db, college=rit.college, name="Beta")
    db.add_all([
        Offer(student_id=rit.student.id, company_id=rit.company.id, ctc=5, role="SE", location="Chennai",
              status=OfferStatus.ISSUED),
        Offer(student_id=rit.student.id, company_id=other.id, ctc=7.5, role="SDE", location="Pune",
              status=OfferStatus.ISSUED),
    ])
    db.commit()
    out = make_client("rit").get("/api/portal/me/offers", headers=auth(rit.student.user)).json()
    by = {o["company_name"]: o for o in out["offers"]}
    assert by["Beta"]["highest_ctc"] is True and by["RIT Corp"]["highest_ctc"] is False
    assert by["Beta"]["meets_expected_ctc"] is True and by["RIT Corp"]["meets_expected_ctc"] is False
    assert by["Beta"]["preferred_location"] is True and by["RIT Corp"]["preferred_location"] is False


def test_offers_are_only_the_students_own(make_client, auth, db, rit):
    classmate = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.add(Offer(student_id=classmate.id, company_id=rit.company.id, ctc=9, status=OfferStatus.ISSUED))
    db.commit()
    out = make_client("rit").get("/api/portal/me/offers", headers=auth(rit.student.user)).json()
    assert out["offers"] == []


# --- staff readiness analytics -----------------------------------------------


def test_cohort_readiness_for_leadership(make_client, auth, db, rit):
    rit.student.career_targets = [{"role": "Software Developer", "skills": []}]
    skills.record(db, rit.student, "Python, Git", source="officer")
    untargeted = factories.make_student(db, college=rit.college, roll_number="rit-002")
    placed = factories.make_student(db, college=rit.college, roll_number="rit-003",
                                    placement_status=PlacementStatus.PLACED)
    db.commit()
    c = make_client("rit")
    out = c.get("/api/analytics/readiness", headers=auth(rit.head)).json()
    h = out["headline"]
    assert h["students"] == 2  # placed students are not "seeking"
    assert h["scored"] == 1 and h["no_target"] == 1
    assert out["attention"][0]["roll_number"] == "rit-001"
    assert {m["skill"] for m in out["missing_skills"]} >= {"Data structures & algorithms"}
    assert out["engagement"]["with_target"] == 1

    # With a role, everyone seeking is scored against it, target or not.
    out = c.get("/api/analytics/readiness", headers=auth(rit.head), params={"role": "Data Analyst"}).json()
    assert out["headline"]["scored"] == 2 and out["headline"]["no_target"] == 0
    assert placed.id not in {a["student_id"] for a in out["attention"]}
    assert untargeted.id in {a["student_id"] for a in out["attention"]}


def test_cohort_readiness_stays_in_its_college(make_client, auth, db, rit, bmsce):
    bmsce.student.career_targets = [{"role": "Software Developer", "skills": []}]
    db.commit()
    out = make_client("rit").get("/api/analytics/readiness", headers=auth(rit.head),
                                 params={"role": "Software Developer"}).json()
    assert bmsce.student.id not in {a["student_id"] for a in out["attention"]}


def test_an_officer_sees_only_students_on_their_drives(make_client, auth, db, rit):
    out = make_client("rit").get("/api/analytics/readiness", headers=auth(rit.officer_user),
                                 params={"role": "Software Developer"}).json()
    assert out["scope"] == "officer"
    assert out["headline"]["students"] == 0


def test_students_cannot_read_cohort_readiness(make_client, auth, rit):
    r = make_client("rit").get("/api/analytics/readiness", headers=auth(rit.student.user))
    assert r.status_code == 403
