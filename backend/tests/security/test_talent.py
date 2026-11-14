"""The open recruiter portal (recruiters.myplacements.in).

Student data leaves the college here, to companies nobody at the college
chose, so the edges are the point: only work emails, nothing visible until the
platform owner approves the company, only students who opted in (and whose
college allows it), no name or contact until a profile view is spent, the
monthly view limit holds, and opting out takes effect at once - even for a
company that already opened the profile.
"""

import itertools
from datetime import date, datetime

import pytest

from app.core.config import settings
from app.models.entitlement import GOLD, PlanGrant
from app.models.hiring import APPROVED, PENDING, Employer, HiringOrg, ProfileUnlock
from app.models.student import Student
from app.models.student_skill import STUDENT, TRAINING, StudentSkill
from app.models.user import User, UserRole
from app.services import notifications, payments, talent
from tests import factories

_n = itertools.count(1)

SIGNUP = {"full_name": "Priya HR", "email": "priya@acme.com", "password": "correct-horse",
          "company_name": "Acme Corp", "job_title": "Talent Partner"}


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "send_verification_email", lambda **kw: sent.append(kw) or notifications.SENT)
    monkeypatch.setattr(notifications, "send_employer_approved_email", lambda **kw: sent.append(kw) or notifications.SENT)
    return sent


def _employer(db, *, domain="acme.com", status=APPROVED, email=None):
    org = db.query(HiringOrg).filter_by(email_domain=domain).first()
    if org is None:
        org = HiringOrg(name=domain.split(".")[0].title(), email_domain=domain, status=status)
        db.add(org)
        db.flush()
    user = User(email=email or f"hr{next(_n)}@{domain}", full_name="Hiring Person",
                hashed_password="x", role=UserRole.EMPLOYER, college_id=None, is_active=True,
                email_verified_at=datetime.utcnow())
    db.add(user)
    db.flush()
    db.add(Employer(user_id=user.id, org_id=org.id))
    db.commit()
    return user, org


def _independent(db, name="Asha Rao", *, open_=True, skills=(), resume="/api/uploads/resumes/asha.pdf"):
    user = User(email=f"{name.split()[0].lower()}{next(_n)}@example.com", full_name=name,
                hashed_password="x", role=UserRole.STUDENT, college_id=None, is_active=True,
                email_verified_at=datetime.utcnow())
    db.add(user)
    db.flush()
    s = Student(user_id=user.id, college_id=None, branch="Computer Science", batch_year=2027,
                programme="B.Tech", open_to_recruiters=open_, resume_url=resume)
    db.add(s)
    db.flush()
    for skill, source in skills:
        db.add(StudentSkill(student_id=s.id, skill=skill.lower(), label=skill, source=source))
    db.commit()
    return s


def _hr(make_client, auth, user):
    return make_client("recruiters"), auth(user)


# --- Sign-up --------------------------------------------------------------------


def test_sign_up_needs_a_work_email(make_client, db, outbox):
    c = make_client("recruiters")
    r = c.post("/api/auth/employer/signup", json={**SIGNUP, "email": "priya@gmail.com"})
    assert r.status_code == 422 and "work email" in r.json()["detail"]
    assert db.query(User).filter_by(email="priya@gmail.com").count() == 0


def test_sign_up_answers_only_on_the_recruiter_host(make_client, db, outbox, rit):
    assert make_client("rit").post("/api/auth/employer/signup", json=SIGNUP).status_code == 404
    assert make_client("students").post("/api/auth/employer/signup", json=SIGNUP).status_code == 404


def test_sign_up_creates_a_pending_company_and_colleagues_join_it(make_client, db, outbox):
    c = make_client("recruiters")
    assert c.post("/api/auth/employer/signup", json=SIGNUP).status_code == 202
    assert c.post("/api/auth/employer/signup",
                  json={**SIGNUP, "email": "ravi@ACME.com", "company_name": "Something else"}).status_code == 202
    org = db.query(HiringOrg).one()
    assert (org.name, org.email_domain, org.status) == ("Acme Corp", "acme.com", PENDING)
    users = db.query(User).filter(User.role == UserRole.EMPLOYER).all()
    assert len(users) == 2 and all(not u.is_active and u.college_id is None for u in users)
    assert all(m["url"].startswith("https://recruiters.") for m in outbox)


def test_confirmed_but_unapproved_sees_no_students(make_client, db, outbox):
    _independent(db)
    c = make_client("recruiters")
    c.post("/api/auth/employer/signup", json=SIGNUP)
    login = {"email": SIGNUP["email"], "password": SIGNUP["password"]}
    r = c.post("/api/auth/login", json=login)
    assert r.status_code == 403 and "Confirm your email" in r.json()["detail"]
    r = c.post("/api/auth/employer/verify", json={"token": outbox[-1]["url"].rsplit("/", 1)[-1]})
    assert r.status_code == 200
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert c.get("/api/talent/me", headers=h).json()["org"]["status"] == PENDING
    r = c.get("/api/talent/search", headers=h)
    assert r.status_code == 403 and "awaiting approval" in r.json()["detail"]
    assert c.post("/api/auth/login", json=login).status_code == 200


def test_employers_and_everyone_else_stay_on_their_own_hosts(make_client, auth, db, rit):
    hr, _ = _employer(db)
    assert make_client("rit").get("/api/talent/me", headers=auth(hr)).status_code == 401
    assert make_client("students").get("/api/talent/me", headers=auth(hr)).status_code == 401
    assert make_client().get("/api/talent/me", headers=auth(hr)).status_code == 401
    assert make_client("recruiters").get("/api/portal/me", headers=auth(rit.student.user)).status_code == 401
    student = _independent(db)
    assert make_client("recruiters").get("/api/portal/me", headers=auth(student.user)).status_code == 401


# --- Approval -------------------------------------------------------------------


def test_only_the_owner_approves_and_a_rejection_says_why(make_client, auth, db, outbox, platform_admin, rit):
    hr, org = _employer(db, status=PENDING)
    console = make_client("admin")
    path = f"/api/hiring/orgs/{org.id}/review"
    assert console.post(path, headers=auth(rit.principal), json={"status": "approved"}).status_code in (401, 403)
    assert console.post(path, headers=auth(platform_admin), json={"status": "rejected"}).status_code == 422
    r = console.post(path, headers=auth(platform_admin), json={"status": "approved", "name": "Acme Corporation"})
    assert r.status_code == 200 and r.json()["status"] == APPROVED and r.json()["name"] == "Acme Corporation"
    assert outbox[-1]["to"] == hr.email and outbox[-1]["url"].endswith("/login")


# --- The pool -------------------------------------------------------------------


def test_only_opted_in_students_whose_college_allows_it(make_client, auth, db, rit):
    hr, _ = _employer(db)
    c, h = _hr(make_client, auth, hr)
    shy = _independent(db, "Shy Person", open_=False)
    open_ = _independent(db, "Open Person")
    rit.student.open_to_recruiters = True
    db.commit()

    ids = {r["id"] for r in c.get("/api/talent/search", headers=h).json()["results"]}
    assert open_.id in ids and shy.id not in ids and rit.student.id not in ids

    rit.college.allow_open_recruiters = True
    db.commit()
    ids = {r["id"] for r in c.get("/api/talent/search", headers=h).json()["results"]}
    assert rit.student.id in ids


def test_cards_and_the_shortlist_name_the_college(make_client, auth, db, rit):
    """A recruiter weighs the college as much as the branch, so it is on every
    view of a student - and can be searched for."""
    hr, _ = _employer(db)
    c, h = _hr(make_client, auth, hr)
    solo = _independent(db, "Solo Learner")
    rit.student.open_to_recruiters = True
    rit.college.allow_open_recruiters = True
    db.commit()

    cards = {r["id"]: r for r in c.get("/api/talent/search", headers=h).json()["results"]}
    assert cards[rit.student.id]["college"] == rit.college.name
    assert cards[solo.id]["college"] is None

    by_college = c.get("/api/talent/search", headers=h, params={"college": rit.college.name[:4]}).json()
    assert [r["id"] for r in by_college["results"]] == [rit.student.id]
    alone = c.get("/api/talent/search", headers=h, params={"college": "independent"}).json()
    assert [r["id"] for r in alone["results"]] == [solo.id]
    typed = c.get("/api/talent/search", headers=h, params={"q": rit.college.name.lower()}).json()
    assert [r["id"] for r in typed["results"]] == [rit.student.id]

    for s in (rit.student, solo):
        assert c.put(f"/api/talent/shortlist/{s.id}", headers=h, json={}).status_code in (200, 201, 204)
    listed = {r["student_id"]: r for r in c.get("/api/talent/shortlist", headers=h).json()}
    assert listed[rit.student.id]["college"] == rit.college.name
    assert listed[solo.id]["college"] is None

    rit.student.open_to_recruiters = False
    db.commit()
    gone = {r["student_id"]: r for r in c.get("/api/talent/shortlist", headers=h).json()}[rit.student.id]
    assert gone["available"] is False and gone["college"] is None


def test_a_card_hides_who_it_is_until_a_view_is_spent(make_client, auth, db):
    hr, org = _employer(db)
    s = _independent(db, skills=[("Python", STUDENT)])
    c, h = _hr(make_client, auth, hr)
    card = c.get("/api/talent/search?skills=python", headers=h).json()["results"][0]
    assert card["name"] is None and "email" not in card and card["unlocked"] is False
    assert card["matched"] == ["Python"] and card["has_resume"] is True

    p = c.get(f"/api/talent/students/{s.id}", headers=h).json()
    assert p["name"] == "Asha Rao" and p["email"] == s.user.email and p["links"]["resume"].endswith("asha.pdf")
    assert talent.views_used(db, org) == 1
    c.get(f"/api/talent/students/{s.id}", headers=h)
    colleague, _ = _employer(db)
    c.get(f"/api/talent/students/{s.id}", headers=auth(colleague))
    assert talent.views_used(db, org) == 1  # open for the whole company, once
    assert c.get("/api/talent/search?skills=python", headers=h).json()["results"][0]["name"] == "Asha Rao"


def test_verified_skills_rank_above_claimed_ones(make_client, auth, db):
    hr, _ = _employer(db)
    claimed = _independent(db, "Claimed Skill", skills=[("SQL", STUDENT)])
    trained = _independent(db, "Trained Skill", skills=[("SQL", TRAINING)])
    c, h = _hr(make_client, auth, hr)
    results = c.get("/api/talent/search?skills=sql", headers=h).json()["results"]
    assert [r["id"] for r in results] == [trained.id, claimed.id]
    assert results[0]["match"] == 100 and results[1]["match"] == 70
    only = c.get("/api/talent/search?skills=sql&verified_only=true", headers=h).json()["results"]
    assert [r["id"] for r in only] == [trained.id]


def test_a_students_own_plan_does_not_buy_rank(make_client, auth, db):
    hr, _ = _employer(db)
    a = _independent(db, "Aaa Person", skills=[("Java", STUDENT)])
    b = _independent(db, "Bbb Person", skills=[("Java", STUDENT)])
    db.add(PlanGrant(student_id=b.id, plan=GOLD, starts_on=date(2000, 1, 1)))
    db.commit()
    c, h = _hr(make_client, auth, hr)
    assert [r["id"] for r in c.get("/api/talent/search?skills=java", headers=h).json()["results"]] == [a.id, b.id]


def test_the_monthly_view_limit_holds(make_client, auth, db):
    hr, org = _employer(db)
    c, h = _hr(make_client, auth, hr)
    students = [_independent(db, f"Person {i}") for i in range(talent.PROFILE_VIEWS["free"] + 1)]
    for s in students[:-1]:
        assert c.get(f"/api/talent/students/{s.id}", headers=h).status_code == 200
    r = c.get(f"/api/talent/students/{students[-1].id}", headers=h)
    assert r.status_code == 402 and "Premium includes 100 a month" in r.json()["detail"]
    assert c.get(f"/api/talent/students/{students[0].id}", headers=h).status_code == 200  # already open

    db.add(PlanGrant(org_id=org.id, plan=GOLD, starts_on=date(2000, 1, 1)))
    db.commit()
    assert c.get(f"/api/talent/students/{students[-1].id}", headers=h).status_code == 200


def test_opting_out_takes_effect_even_for_an_opened_profile(make_client, auth, db):
    hr, _ = _employer(db)
    s = _independent(db)
    c, h = _hr(make_client, auth, hr)
    assert c.get(f"/api/talent/students/{s.id}", headers=h).status_code == 200
    assert c.put(f"/api/talent/shortlist/{s.id}", headers=h, json={"note": "call"}).status_code == 200

    me = make_client("students")
    assert me.put("/api/portal/me/visibility", headers=auth(s.user), json={"open": False}).status_code == 200
    assert c.get(f"/api/talent/students/{s.id}", headers=h).status_code == 404
    entry = c.get("/api/talent/shortlist", headers=h).json()[0]
    assert entry["available"] is False and entry["name"] is None


def test_unknown_and_hidden_students_look_the_same(make_client, auth, db):
    hr, _ = _employer(db)
    hidden = _independent(db, open_=False)
    c, h = _hr(make_client, auth, hr)
    a = c.get(f"/api/talent/students/{hidden.id}", headers=h)
    b = c.get("/api/talent/students/999999", headers=h)
    assert (a.status_code, a.json()) == (b.status_code, b.json()) == (404, {"detail": "This profile isn't available."})


# --- Students and colleges ------------------------------------------------------


def test_a_student_sees_who_opened_their_profile(make_client, auth, db):
    hr, org = _employer(db)
    s = _independent(db, open_=False)
    me = make_client("students")
    r = me.put("/api/portal/me/visibility", headers=auth(s.user), json={"open": True})
    assert r.status_code == 200 and r.json()["open"] is True and r.json()["since"]
    make_client("recruiters").get(f"/api/talent/students/{s.id}", headers=auth(hr))
    seen = me.get("/api/portal/me/visibility", headers=auth(s.user)).json()["viewed_by"]
    assert [v["company"] for v in seen] == [org.name]


def test_a_college_student_needs_their_college_to_allow_it(make_client, auth, db, rit):
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.put("/api/portal/me/visibility", headers=h, json={"open": True})
    assert r.status_code == 409 and "college hasn't enabled" in r.json()["detail"]

    path = "/api/colleges/current/open-recruiters"
    assert c.put(path, headers=h, json={"allowed": True}).status_code == 403
    r = c.put(path, headers=auth(rit.principal), json={"allowed": True})
    assert r.status_code == 200 and r.json()["allowed"] is True
    assert c.put("/api/portal/me/visibility", headers=h, json={"open": True}).status_code == 200


# --- Plans ----------------------------------------------------------------------


def test_a_company_buys_a_plan_for_everyone_in_it(make_client, auth, db, monkeypatch):
    from tests.security.test_payments import FakeCashfree

    monkeypatch.setattr(settings, "CASHFREE_APP_ID", "TEST-app")
    monkeypatch.setattr(settings, "CASHFREE_SECRET_KEY", "TEST-secret")
    fake = FakeCashfree()
    monkeypatch.setattr(payments, "_cashfree", fake)

    hr, org = _employer(db)
    colleague, _ = _employer(db)
    c, h = _hr(make_client, auth, hr)
    out = c.post("/api/talent/plan/checkout", headers=h, json={"plan": "premium", "period": "month"}).json()
    assert out["amount_inr"] == talent.PRICES_INR["premium"]["month"]
    assert fake.orders[out["order_id"]]["customer_details"]["customer_email"] == hr.email
    fake.pay(out["order_id"])
    r = c.post(f"/api/talent/plan/orders/{out['order_id']}/confirm", headers=auth(colleague))
    assert r.status_code == 200 and r.json()["paid"] is True
    plan = c.get("/api/talent/plan", headers=h).json()
    assert plan["plan"] == "premium" and plan["views"]["limit"] == 100
    assert db.query(PlanGrant).filter_by(org_id=org.id).one().student_id is None
