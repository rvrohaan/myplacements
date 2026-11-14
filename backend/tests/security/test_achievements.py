"""Achievements and their verification.

What matters here is that "verified" keeps meaning something: a student cannot
grant it, editing a verified item withdraws it, staff in one college cannot
touch another's, and the free-text columns the rest of the app reads stay in
step with the rows.
"""

from app.models.achievement import Achievement
from app.services import achievements
from tests import factories

PROJECT = {"kind": "project", "title": "Library management app", "organisation": None,
           "skills": ["React", "react", "FastAPI"], "url": "https://github.com/x/lib"}


def _add(client, auth, student, **kw):
    r = client.post("/api/portal/me/achievements", headers=auth(student.user), json={**PROJECT, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_old_free_text_becomes_rows_on_first_read(make_client, auth, db, rit):
    rit.student.projects = "Weather app\nChat bot"
    rit.student.internships = "Research intern, department lab"
    db.commit()
    items = make_client("rit").get("/api/portal/me/achievements", headers=auth(rit.student.user)).json()["items"]
    assert sorted((i["kind"], i["title"]) for i in items) == [
        # Short on both sides of the comma, and still one internship.
        ("internship", "Research intern, department lab"),
        ("project", "Chat bot"), ("project", "Weather app"),
    ]
    assert {i["source"] for i in items} == {"import"} and all(i["editable"] for i in items)


def test_adding_keeps_the_free_text_cache_in_step(make_client, auth, db, rit):
    rit.student.projects = "Weather app"
    db.commit()
    row = _add(make_client("rit"), auth, rit.student, submit=True)
    assert row["status"] == "pending" and row["skills"] == ["React", "FastAPI"]
    db.refresh(rit.student)
    assert rit.student.projects.splitlines() == ["Weather app", "Library management app"]


def test_links_must_be_web_links(make_client, auth, rit):
    r = make_client("rit").post("/api/portal/me/achievements", headers=auth(rit.student.user),
                                json={**PROJECT, "url": "javascript:alert(1)"})
    assert r.status_code == 422


def test_a_student_cannot_review_their_own(make_client, auth, rit):
    c = make_client("rit")
    row = _add(c, auth, rit.student, submit=True)
    r = c.post(f"/api/achievements/{row['id']}/review", headers=auth(rit.student.user),
               json={"decision": "verify"})
    assert r.status_code == 403
    assert c.get("/api/achievements", headers=auth(rit.student.user)).status_code == 403


def test_staff_verify_and_the_passport_says_so(make_client, auth, db, rit):
    c = make_client("rit")
    row = _add(c, auth, rit.student, submit=True)
    queue = c.get("/api/achievements", headers=auth(rit.coordinator)).json()
    assert queue["pending"] == 1 and queue["items"][0]["student"]["id"] == rit.student.id

    r = c.post(f"/api/achievements/{row['id']}/review", headers=auth(rit.coordinator),
               json={"decision": "verify", "note": "Saw the demo"})
    assert r.status_code == 200 and r.json()["status"] == "verified"
    assert r.json()["reviewer_name"] == rit.coordinator.full_name

    preview = c.get("/api/portal/me/passport", headers=auth(rit.student.user)).json()["preview"]
    assert preview["projects"][0]["title"] == "Library management app"
    assert preview["projects"][0]["level"] == "verified"


def test_a_rejection_needs_a_reason(make_client, auth, rit):
    c = make_client("rit")
    row = _add(c, auth, rit.student, submit=True)
    url = f"/api/achievements/{row['id']}/review"
    assert c.post(url, headers=auth(rit.officer_user), json={"decision": "reject"}).status_code == 422
    r = c.post(url, headers=auth(rit.officer_user), json={"decision": "reject", "note": "Repo is empty"})
    assert r.json()["status"] == "rejected"
    # Fixed and sent back: allowed after a rejection.
    again = c.post(f"/api/portal/me/achievements/{row['id']}/submit", headers=auth(rit.student.user))
    assert again.status_code == 200 and again.json()["status"] == "pending"
    assert again.json()["review_note"] is None


def test_editing_a_verified_item_withdraws_the_verification(make_client, auth, rit):
    c = make_client("rit")
    row = _add(c, auth, rit.student, submit=True)
    c.post(f"/api/achievements/{row['id']}/review", headers=auth(rit.head), json={"decision": "verify"})
    r = c.put(f"/api/portal/me/achievements/{row['id']}", headers=auth(rit.student.user),
              json={**PROJECT, "title": "Library app with payments"})
    assert r.status_code == 200
    assert r.json()["status"] == "unreviewed" and r.json()["reviewer_name"] is None


def test_saving_unchanged_keeps_the_verification(make_client, auth, rit):
    c = make_client("rit")
    row = _add(c, auth, rit.student, submit=True)
    c.post(f"/api/achievements/{row['id']}/review", headers=auth(rit.head), json={"decision": "verify"})
    r = c.put(f"/api/portal/me/achievements/{row['id']}", headers=auth(rit.student.user),
              json={**PROJECT, "skills": ["React", "FastAPI"]})
    assert r.json()["status"] == "verified"


def test_staff_cannot_reach_another_colleges_items(make_client, auth, rit, bmsce):
    row = _add(make_client("rit"), auth, rit.student, submit=True)
    c = make_client("bmsce")
    assert c.get("/api/achievements", headers=auth(bmsce.head)).json()["items"] == []
    r = c.post(f"/api/achievements/{row['id']}/review", headers=auth(bmsce.head), json={"decision": "verify"})
    assert r.status_code == 404


def test_a_student_cannot_touch_another_students_items(make_client, auth, db, rit):
    other = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    c = make_client("rit")
    row = _add(c, auth, rit.student)
    for method, url in (("put", f"/api/portal/me/achievements/{row['id']}"),
                        ("delete", f"/api/portal/me/achievements/{row['id']}"),
                        ("post", f"/api/portal/me/achievements/{row['id']}/submit")):
        kw = {"json": PROJECT} if method == "put" else {}
        assert getattr(c, method)(url, headers=auth(other.user), **kw).status_code == 404


def test_an_office_entry_is_not_the_students_to_change(make_client, auth, db, rit):
    achievements.record_text(db, rit.student, "project", "Campus ERP module")
    db.commit()
    row = db.query(Achievement).filter_by(student_id=rit.student.id).one()
    assert row.source == "officer"
    c = make_client("rit")
    assert c.delete(f"/api/portal/me/achievements/{row.id}", headers=auth(rit.student.user)).status_code == 403


def test_an_officer_editing_the_text_keeps_the_students_own_rows(make_client, auth, db, rit):
    c = make_client("rit")
    _add(c, auth, rit.student, submit=True)
    r = c.put(f"/api/students/{rit.student.id}", headers=auth(rit.head),
              json={"projects": "Campus ERP module"})
    assert r.status_code == 200, r.text
    titles = {(a.title, a.source) for a in db.query(Achievement).filter_by(student_id=rit.student.id)}
    assert titles == {("Library management app", "student"), ("Campus ERP module", "officer")}
    db.refresh(rit.student)
    assert set(rit.student.projects.splitlines()) == {"Library management app", "Campus ERP module"}


def test_submitting_tells_the_people_who_verify(make_client, auth, db, rit):
    from app.models.notification import Notification

    _add(make_client("rit"), auth, rit.student, submit=True)
    to = {n.user_id for n in db.query(Notification).filter_by(type="achievement.submitted")}
    assert rit.coordinator.id in to and rit.officer_user.id in to
    assert rit.head.id not in to


def test_verifying_raises_the_students_readiness(make_client, auth, db, rit):
    from app.services import readiness

    c = make_client("rit")
    row = _add(c, auth, rit.student, submit=True)

    def projects_score():
        db.expire_all()
        out = readiness.score_role(readiness.gather(db, rit.student), "Dev", [])
        return next(x for x in out["components"] if x["key"] == "projects")["score"]

    before = projects_score()
    c.post(f"/api/achievements/{row['id']}/review", headers=auth(rit.coordinator), json={"decision": "verify"})
    assert projects_score() > before
