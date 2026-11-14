"""Mentoring: a new kind of account, so first that it opens nothing it shouldn't.

The mentor role is the first non-staff, non-student role. Before it existed the
staff gate was "anyone but a student", which would have let every invited
alumnus into the staff app - so the gate is now an allowlist, and the first
tests here pin that.
"""

from datetime import datetime, timedelta

import pytest

from app.models.drive import DriveStatus
from app.models.mentoring import ACTIVE, Mentor, MentorSession
from app.models.student import PlacementStatus
from app.models.user import UserRole
from tests import factories


def make_mentor(db, college, *, kind="alumni", status=ACTIVE, user=None, **kw):
    user = user or factories.make_user(db, college=college, role=UserRole.MENTOR)
    m = Mentor(college_id=college.id, user_id=user.id, kind=kind, status=status,
               weekly_capacity=kw.pop("weekly_capacity", 2), **kw)
    db.add(m)
    db.flush()
    return m


def _future(hours=48):
    return (datetime.utcnow() + timedelta(hours=hours)).isoformat() + "Z"


def _request(c, auth, student, mentor, **kw):
    return c.post("/api/portal/mentoring/sessions", headers=auth(student.user), json={
        "mentor_id": mentor.id, "topic": kw.get("topic", "Career guidance"),
        "message": kw.get("message", "I'd like advice on preparing for product companies."),
    })


# --- the account boundary ----------------------------------------------------


@pytest.mark.parametrize("path", ["/api/students", "/api/companies", "/api/hr-contacts", "/api/analytics/overview", "/api/mentoring"])
def test_a_mentor_account_is_not_staff(make_client, auth, db, rit, path):
    m = make_mentor(db, rit.college)
    assert make_client("rit").get(path, headers=auth(m.user)).status_code == 403


def test_a_mentor_is_not_a_student_either(make_client, auth, db, rit):
    m = make_mentor(db, rit.college)
    assert make_client("rit").get("/api/portal/me", headers=auth(m.user)).status_code == 403


def test_a_mentor_reaches_their_inbox(make_client, auth, db, rit):
    m = make_mentor(db, rit.college, company="Zoho")
    r = make_client("rit").get("/api/mentor/me", headers=auth(m.user))
    assert r.status_code == 200 and r.json()["company"] == "Zoho"


def test_people_without_a_mentor_profile_have_no_inbox(make_client, auth, rit):
    c = make_client("rit")
    assert c.get("/api/mentor/me", headers=auth(rit.officer_user)).status_code == 403
    assert c.get("/api/mentor/me", headers=auth(rit.student.user)).status_code == 403


def test_mentor_accounts_cannot_be_made_from_people(make_client, auth, rit):
    r = make_client("rit").post("/api/users", headers=auth(rit.head), json={
        "email": "x@example.com", "full_name": "X Y", "role": "mentor"})
    assert r.status_code == 400


def test_mentors_are_not_listed_as_staff(make_client, auth, db, rit):
    m = make_mentor(db, rit.college)
    people = make_client("rit").get("/api/users", headers=auth(rit.head)).json()
    assert m.user_id not in {u["id"] for u in people}


# --- the roster ----------------------------------------------------------------


def test_leadership_invites_an_external_mentor(make_client, auth, db, rit):
    r = make_client("rit").post("/api/mentoring", headers=auth(rit.head), json={
        "full_name": "Priya Nair", "email": "Priya@Example.com", "kind": "alumni",
        "company": "Zoho", "designation": "Senior Engineer", "groups": ["Software Developer", "Nonsense"],
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["invite"]["url"].startswith("https://rit.")
    assert body["mentor"]["groups"] == ["Software Developer"]  # unknown groups dropped
    assert body["mentor"]["invite_pending"] is True
    m = db.get(Mentor, body["mentor"]["id"])
    assert m.user.role == UserRole.MENTOR and m.user.email == "priya@example.com"


def test_an_officer_can_read_but_not_add(make_client, auth, rit):
    c = make_client("rit")
    assert c.get("/api/mentoring", headers=auth(rit.officer_user)).status_code == 200
    r = c.post("/api/mentoring", headers=auth(rit.officer_user), json={
        "full_name": "A B", "email": "ab@example.com", "kind": "industry"})
    assert r.status_code == 403


def test_a_faculty_mentor_keeps_their_staff_account(make_client, auth, db, rit):
    c = make_client("rit")
    r = c.post("/api/mentoring/faculty", headers=auth(rit.head), json={"user_id": rit.coordinator.id, "groups": ["General"]})
    assert r.status_code == 201
    assert c.get("/api/mentor/me", headers=auth(rit.coordinator)).status_code == 200
    assert c.get("/api/students", headers=auth(rit.coordinator)).status_code == 200  # still staff


def test_another_colleges_mentor_is_not_editable(make_client, auth, db, rit, bmsce):
    m = make_mentor(db, bmsce.college)
    r = make_client("rit").put(f"/api/mentoring/{m.id}", headers=auth(rit.head), json={"status": "paused"})
    assert r.status_code == 404


# --- directory and matching ----------------------------------------------------------


def test_the_directory_puts_alumni_at_your_drive_companies_first(make_client, auth, db, rit):
    rit.drive.status = DriveStatus.UPCOMING
    rit.student.career_targets = [{"role": "Data Analyst", "skills": []}]
    other = make_mentor(db, rit.college, company="Somewhere Else")
    at_drive = make_mentor(db, rit.college, company=rit.company.name, groups=["Data Analyst"])
    paused = make_mentor(db, rit.college, status="paused")
    db.commit()
    out = make_client("rit").get("/api/portal/mentoring/mentors", headers=auth(rit.student.user)).json()
    ids = [m["id"] for m in out["mentors"]]
    assert ids[0] == at_drive.id and other.id in ids and paused.id not in ids
    top = out["mentors"][0]
    assert any("where you have a drive" in r for r in top["reasons"])
    assert any("Data Analyst" in r for r in top["reasons"])
    assert "email" not in top


# --- sessions ------------------------------------------------------------------------


def test_a_full_session_lifecycle(make_client, auth, db, rit):
    m = make_mentor(db, rit.college)
    rit.student.passport_token = "tok"
    db.commit()
    c = make_client("rit")
    s = _request(c, auth, rit.student, m).json()
    assert s["status"] == "requested" and s["meeting_link"] is None

    inbox = c.get("/api/mentor/sessions", headers=auth(m.user)).json()
    card = inbox[0]["student"]
    assert card["name"] == rit.student.full_name and card["passport_path"] == "/p/tok"
    assert "cgpa" not in card and "backlogs" not in card and "risk_category" not in card

    r = c.post(f"/api/mentor/sessions/{s['id']}/accept", headers=auth(m.user),
               json={"scheduled_at": _future(), "meeting_link": "https://meet.example.com/abc"})
    assert r.status_code == 200 and r.json()["status"] == "scheduled"
    mine = c.get("/api/portal/mentoring/sessions", headers=auth(rit.student.user)).json()[0]
    assert mine["meeting_link"] == "https://meet.example.com/abc"

    assert c.post(f"/api/portal/mentoring/sessions/{s['id']}/rate", headers=auth(rit.student.user),
                  json={"rating": 5}).status_code == 400  # not happened yet
    c.post(f"/api/mentor/sessions/{s['id']}/complete", headers=auth(m.user), json={"note": "Great chat"})
    r = c.post(f"/api/portal/mentoring/sessions/{s['id']}/rate", headers=auth(rit.student.user),
               json={"rating": 5, "feedback": "Very useful"})
    assert r.status_code == 200
    assert c.get("/api/mentor/me", headers=auth(m.user)).json()["rating"] == 5.0


def test_accept_rejects_bad_times_and_links(make_client, auth, db, rit):
    m = make_mentor(db, rit.college)
    db.commit()
    c = make_client("rit")
    sid = _request(c, auth, rit.student, m).json()["id"]
    url = f"/api/mentor/sessions/{sid}/accept"
    past = (datetime.utcnow() - timedelta(days=1)).isoformat() + "Z"
    assert c.post(url, headers=auth(m.user), json={"scheduled_at": past, "meeting_link": "https://x.y/z"}).status_code == 400
    assert c.post(url, headers=auth(m.user), json={"scheduled_at": _future(), "meeting_link": "javascript:alert(1)"}).status_code == 400


def test_one_open_request_per_mentor_and_three_in_all(make_client, auth, db, rit):
    mentors = [make_mentor(db, rit.college, weekly_capacity=5) for _ in range(4)]
    db.commit()
    c = make_client("rit")
    assert _request(c, auth, rit.student, mentors[0]).status_code == 201
    assert _request(c, auth, rit.student, mentors[0]).status_code == 400
    flags = {m["id"]: m["requested"] for m in c.get("/api/portal/mentoring/mentors", headers=auth(rit.student.user)).json()["mentors"]}
    assert flags[mentors[0].id] is True and flags[mentors[1].id] is False
    assert _request(c, auth, rit.student, mentors[1]).status_code == 201
    assert _request(c, auth, rit.student, mentors[2]).status_code == 201
    r = _request(c, auth, rit.student, mentors[3])
    assert r.status_code == 400 and "3 open requests" in r.json()["detail"]


def test_a_full_mentor_takes_no_more_requests(make_client, auth, db, rit):
    m = make_mentor(db, rit.college, weekly_capacity=1)
    other = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    c = make_client("rit")
    assert _request(c, auth, other, m).status_code == 201
    r = _request(c, auth, rit.student, m)
    assert r.status_code == 400 and "fully booked" in r.json()["detail"]


def test_a_mentor_cannot_touch_another_mentors_session(make_client, auth, db, rit):
    mine, theirs = make_mentor(db, rit.college), make_mentor(db, rit.college)
    db.commit()
    c = make_client("rit")
    sid = _request(c, auth, rit.student, theirs).json()["id"]
    r = c.post(f"/api/mentor/sessions/{sid}/decline", headers=auth(mine.user), json={})
    assert r.status_code == 404
    assert db.get(MentorSession, sid).status == "requested"


def test_a_student_cannot_book_a_mentor_from_another_college(make_client, auth, db, rit, bmsce):
    m = make_mentor(db, bmsce.college)
    db.commit()
    assert _request(make_client("rit"), auth, rit.student, m).status_code == 404


# --- Q&A groups ----------------------------------------------------------------------


def test_anonymous_questions_are_anonymous_to_everyone_but_staff(make_client, auth, db, rit):
    m = make_mentor(db, rit.college, groups=["Software Developer"])
    classmate = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    c = make_client("rit")
    r = c.post("/api/portal/mentoring/questions", headers=auth(rit.student.user), json={
        "group": "Software Developer", "title": "How much DSA is enough for service companies?", "anonymous": True})
    assert r.status_code == 201
    name = rit.student.full_name
    assert c.get("/api/portal/mentoring/questions", headers=auth(classmate.user)).json()[0]["asked_by"] == "A student"
    assert c.get("/api/mentor/questions", headers=auth(m.user)).json()[0]["asked_by"] == "A student"
    assert c.get("/api/mentoring/questions", headers=auth(rit.head)).json()[0]["asked_by"] == name


def test_mentors_answer_and_students_only_delete_their_own(make_client, auth, db, rit):
    m = make_mentor(db, rit.college, groups=["General"])
    classmate = factories.make_student(db, college=rit.college, roll_number="rit-002")
    db.commit()
    c = make_client("rit")
    qid = c.post("/api/portal/mentoring/questions", headers=auth(rit.student.user), json={
        "group": "General", "title": "Is it worth doing an MBA right after B.Tech?"}).json()["id"]
    r = c.post(f"/api/mentor/questions/{qid}/answers", headers=auth(m.user), json={"body": "Usually work two or three years first."})
    assert r.status_code == 201 and r.json()["answers"][0]["mentor"]["id"] == m.id
    assert c.delete(f"/api/portal/mentoring/questions/{qid}", headers=auth(classmate.user)).status_code == 404
    assert c.delete(f"/api/portal/mentoring/questions/{qid}", headers=auth(rit.student.user)).status_code == 204


def test_questions_stay_inside_their_college(make_client, auth, db, rit, bmsce):
    c = make_client("rit")
    c.post("/api/portal/mentoring/questions", headers=auth(rit.student.user), json={
        "group": "General", "title": "A question only RIT should see"})
    out = make_client("bmsce").get("/api/portal/mentoring/questions", headers=auth(bmsce.student.user)).json()
    assert out == []


# --- peer mentors -------------------------------------------------------------------


def test_only_placed_students_can_volunteer(make_client, auth, rit):
    r = make_client("rit").post("/api/portal/mentoring/volunteer", headers=auth(rit.student.user), json={})
    assert r.status_code == 403


def test_a_placed_senior_is_listed_only_after_approval(make_client, auth, db, rit):
    senior = factories.make_student(db, college=rit.college, roll_number="rit-009",
                                    placement_status=PlacementStatus.PLACED)
    db.commit()
    c = make_client("rit")
    r = c.post("/api/portal/mentoring/volunteer", headers=auth(senior.user), json={"groups": ["General"]})
    assert r.status_code == 201 and r.json()["status"] == "pending"
    directory = lambda: [m["id"] for m in c.get("/api/portal/mentoring/mentors", headers=auth(rit.student.user)).json()["mentors"]]  # noqa: E731
    mid = db.query(Mentor).filter(Mentor.user_id == senior.user_id).one().id
    assert mid not in directory()
    assert c.get("/api/mentor/me", headers=auth(senior.user)).status_code == 403  # not yet approved
    c.put(f"/api/mentoring/{mid}", headers=auth(rit.head), json={"status": "active"})
    assert mid in directory()
    assert c.get("/api/mentor/me", headers=auth(senior.user)).status_code == 200
    # A senior never sees themselves in their own directory.
    own = c.get("/api/portal/mentoring/mentors", headers=auth(senior.user)).json()["mentors"]
    assert mid not in [m["id"] for m in own]
