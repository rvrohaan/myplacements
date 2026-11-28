"""Students with no college, on student.myplacements.in.

A new kind of account crossing the oldest boundary in the app - the tenant -
so most of this file is about the edges: sign-up must not reveal who has an
account, an account must not work before its email is confirmed, the student
host must accept only these students and they must be accepted nowhere else,
and the college-only parts of the portal must say no rather than leak.
"""

from datetime import datetime, timedelta

import pytest

from app.models.invite import UserInvite
from app.models.job_lead import JobPosting
from app.models.student import Student
from app.models.user import User
from app.services import notifications

SIGNUP = {"full_name": "Asha Rao", "email": "asha@example.com", "password": "correct-horse",
          "branch": "Commerce", "graduation_year": 2027, "programme": "B.Com"}


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "send_verification_email",
                        lambda **kw: sent.append(kw) or notifications.SENT)
    monkeypatch.setattr(notifications, "send_invite_email",
                        lambda **kw: sent.append(kw) or notifications.SENT)
    return sent


def _token(mail) -> str:
    return mail["url"].rsplit("/", 1)[-1]


def _signed_up(make_client, outbox, db, **over):
    c = make_client("students")
    r = c.post("/api/auth/student/signup", json={**SIGNUP, **over})
    assert r.status_code == 202, r.text
    return c


def _verified(make_client, outbox, db):
    c = _signed_up(make_client, outbox, db)
    r = c.post("/api/auth/student/verify", json={"token": _token(outbox[-1])})
    assert r.status_code == 200, r.text
    return c, {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_sign_up_creates_an_inactive_college_less_student(make_client, db, outbox):
    _signed_up(make_client, outbox, db)
    user = db.query(User).filter_by(email="asha@example.com").one()
    student = db.query(Student).filter_by(user_id=user.id).one()
    assert (user.is_active, user.college_id, user.email_verified_at) == (False, None, None)
    assert (student.college_id, student.roll_number, student.branch, student.batch_year) == (None, None, "Commerce", 2027)
    assert outbox[0]["url"].startswith("https://students.") and "/verify-email/" in outbox[0]["url"]


def test_no_sign_in_before_the_email_is_confirmed(make_client, db, outbox):
    c = _signed_up(make_client, outbox, db)
    r = c.post("/api/auth/login", json={"email": SIGNUP["email"], "password": SIGNUP["password"]})
    assert r.status_code == 403 and "Confirm your email" in r.json()["detail"]


def test_confirming_signs_in_and_the_link_works_once(make_client, db, outbox):
    c = _signed_up(make_client, outbox, db)
    token = _token(outbox[-1])
    r = c.post("/api/auth/student/verify", json={"token": token})
    assert r.status_code == 200 and r.json()["user"]["college_id"] is None
    assert c.post("/api/auth/student/verify", json={"token": token}).status_code == 400
    login = c.post("/api/auth/login", json={"email": SIGNUP["email"], "password": SIGNUP["password"]})
    assert login.status_code == 200
    me = c.get("/api/portal/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert me.status_code == 200 and me.json()["roll_number"] is None


def test_sign_up_never_says_who_is_registered(make_client, db, outbox, rit):
    c = make_client("students")
    taken = c.post("/api/auth/student/signup", json={**SIGNUP, "email": rit.head.email})
    fresh = c.post("/api/auth/student/signup", json=SIGNUP)
    assert taken.status_code == fresh.status_code == 202 and taken.json() == fresh.json()
    # Nobody else's account was touched, and they were sent nothing.
    assert [m["to"] for m in outbox] == [SIGNUP["email"]]
    db.refresh(rit.head)
    assert rit.head.college_id == rit.college.id


def test_resending_is_throttled(make_client, db, outbox):
    c = _signed_up(make_client, outbox, db)
    c.post("/api/auth/student/resend", json={"email": SIGNUP["email"]})
    assert len(outbox) == 1
    for inv in db.query(UserInvite):
        inv.created_at = datetime.utcnow() - timedelta(minutes=2)
    db.commit()
    c.post("/api/auth/student/resend", json={"email": SIGNUP["email"]})
    assert len(outbox) == 2
    # The newer link replaces the older one.
    assert c.post("/api/auth/student/verify", json={"token": _token(outbox[0])}).status_code == 400


def test_sign_up_only_on_the_student_host(make_client, rit):
    for host in ("rit", None, "admin"):
        assert make_client(host).post("/api/auth/student/signup", json=SIGNUP).status_code == 404


def test_the_student_host_admits_only_college_less_students(make_client, auth, db, outbox, rit):
    c, h = _verified(make_client, outbox, db)
    assert c.get("/api/portal/me", headers=h).status_code == 200
    # A college student's or staff member's token is no good on the student host...
    student_host = make_client("students")
    assert student_host.get("/api/portal/me", headers=auth(rit.student.user)).status_code == 401
    assert student_host.get("/api/students", headers=auth(rit.head)).status_code == 401
    # ...and an independent student's is no good on a college's.
    assert make_client("rit").get("/api/portal/me", headers=h).status_code == 401


def test_college_people_cannot_sign_in_on_the_student_host(make_client, db, rit):
    from app.core.security import get_password_hash

    rit.head.hashed_password = get_password_hash("pw-123456")
    db.commit()
    r = make_client("students").post("/api/auth/login", json={"email": rit.head.email, "password": "pw-123456"})
    assert r.status_code == 401


def test_forgot_password_sends_a_student_host_reset_link(make_client, db, outbox):
    c, _ = _verified(make_client, outbox, db)
    c.post("/api/auth/student/forgot", json={"email": SIGNUP["email"]})
    reset = outbox[-1]
    assert reset["is_reset"] and reset["url"].startswith("https://students.")
    token = _token(reset)
    assert c.get(f"/api/auth/invite/{token}").status_code == 200
    # The same link is no good on a college host.
    assert make_client("rit").get(f"/api/auth/invite/{token}").status_code == 404
    r = c.post(f"/api/auth/invite/{token}/accept", json={"new_password": "brand-new-pass"})
    assert r.status_code == 200
    assert c.post("/api/auth/login", json={"email": SIGNUP["email"], "password": "brand-new-pass"}).status_code == 200


def test_college_only_parts_say_no(make_client, db, outbox):
    c, h = _verified(make_client, outbox, db)
    assert c.get("/api/portal/mentoring/mentors", headers=h).status_code == 403
    row = c.post("/api/portal/me/achievements", headers=h,
                 json={"kind": "project", "title": "Budget tracker", "submit": True})
    assert row.status_code == 409 and "college" in row.json()["detail"]
    ok = c.post("/api/portal/me/achievements", headers=h, json={"kind": "project", "title": "Budget tracker"})
    assert ok.status_code == 201


def test_the_coach_and_plans_work_without_a_college(make_client, db, outbox):
    c, h = _verified(make_client, outbox, db)
    sub = c.get("/api/portal/me/subscription", headers=h).json()
    assert sub["plan"] == "free"
    readiness = c.get("/api/portal/me/readiness", headers=h, params={"role": "Data Analyst"}).json()
    assert readiness["roles"][0]["requirements_source"] == "the standard Data Analyst profile"
    gap = c.get("/api/portal/me/employers/typed", headers=h,
                params={"company_name": "Zomato", "job_role": "Data Analyst"}).json()
    assert gap["company"] == {"id": None, "name": "Zomato", "sector": None, "hiring_pattern": None, "location": None}
    assert gap["eligibility"] == [] and gap["drives"] == []
    assert all("verification" not in s["detail"] for s in gap["next_steps"])


def test_openings_are_verified_postings_for_independents_only(make_client, auth, db, outbox, rit):
    now = datetime.utcnow()
    db.add_all([
        JobPosting(company_name="Acme", role_title="Analyst", lead_type="job", verified=True,
                   dedupe_key="acme|analyst", discovered_at=now, source_url="https://acme.example/jobs/1"),
        JobPosting(company_name="Shady", role_title="Intern", lead_type="internship", verified=False,
                   dedupe_key="shady|intern", discovered_at=now),
        JobPosting(company_name="Old", role_title="Dev", lead_type="job", verified=True,
                   dedupe_key="old|dev", discovered_at=now - timedelta(days=60)),
    ])
    db.commit()
    c, h = _verified(make_client, outbox, db)
    assert [o["company_name"] for o in c.get("/api/portal/me/openings", headers=h).json()] == ["Acme"]
    assert make_client("rit").get("/api/portal/me/openings", headers=auth(rit.student.user)).status_code == 403


def test_a_passport_opens_only_on_its_own_kind_of_host(make_client, auth, db, outbox, rit):
    c, h = _verified(make_client, outbox, db)
    token = c.post("/api/portal/me/passport", headers=h).json()["token"]
    assert make_client("students").get(f"/api/passport/{token}").status_code == 200
    assert make_client("rit").get(f"/api/passport/{token}").status_code == 404
    college_token = make_client("rit").post("/api/portal/me/passport", headers=auth(rit.student.user)).json()["token"]
    assert make_client("students").get(f"/api/passport/{college_token}").status_code == 404


def test_no_college_may_take_the_student_codes(make_client, auth, platform_admin):
    for code in ("students", "student"):
        r = make_client("admin").post("/api/colleges", headers=auth(platform_admin),
                                      json={"name": "Student College", "code": code, "admin_email": "x@example.com",
                                            "admin_name": "X"})
        assert r.status_code == 422, code


def test_links_follow_the_link_domain(monkeypatch):
    from app.core import links
    from app.core.config import settings

    monkeypatch.setattr(settings, "LINK_SCHEME", "http")
    monkeypatch.setattr(settings, "LINK_BASE_DOMAIN", "localhost:5173")
    assert links.student_url("/verify-email/x") == "http://students.localhost:5173/verify-email/x"
    monkeypatch.setattr(settings, "LINK_BASE_DOMAIN", "")
    assert links.student_url("/x").endswith(f"students.{settings.BASE_DOMAIN}/x")


def test_a_typed_employer_stays_on_the_target(make_client, db, outbox):
    c, h = _verified(make_client, outbox, db)
    targets = [{"role": "Software Developer", "company": "Wipro"},
               {"role": "Software Developer", "company": "wipro"},
               {"role": "Software Developer", "company": "Infosys"},
               {"role": "Software Developer"}]
    r = c.put("/api/portal/me/career", headers=h, json={"targets": targets})
    assert r.status_code == 200, r.text
    assert [(t["role"], t.get("company")) for t in r.json()["targets"]] == [
        ("Software Developer", "Wipro"), ("Software Developer", "Infosys"), ("Software Developer", None)]
