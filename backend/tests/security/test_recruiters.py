"""Recruiter access: an outside company's login into one college's students.

The highest-stakes boundary in the coach work, so most of this file is about
what a recruiter must not reach: another company's drives, another college,
ineligible students, the staff app, contact details, and anything past the
shortlist stage of the pipeline.
"""

import pytest

from app.models.drive import DriveParticipant, DriveStatus, ParticipantStatus
from app.models.recruiter import Recruiter
from app.models.student import PlacementStatus
from app.models.user import UserRole
from app.services import skills
from tests import factories


def make_recruiter(db, tenant, company=None, *, active=True):
    company = company or tenant.company
    user = factories.make_user(db, college=tenant.college, role=UserRole.RECRUITER)
    r = Recruiter(college_id=tenant.college.id, company_id=company.id, user_id=user.id, is_active=active)
    db.add(r)
    db.flush()
    return r


@pytest.fixture
def setup(db, rit):
    """An open drive at RIT Corp needing CGPA 7 and CSE/ISE, with students on
    every side of the line."""
    rit.drive.status = DriveStatus.UPCOMING
    rit.drive.min_cgpa = 7.0
    rit.drive.eligible_branches = "CSE, ISE"
    rit.drive.max_backlogs = 0
    rit.drive.job_role = "Software Developer"
    rit.student.cgpa = 8.5  # rit-001, CSE: eligible
    skills.record(db, rit.student, "Python, Git", source="officer")
    s = {
        "eligible": rit.student,
        "low_cgpa": factories.make_student(db, college=rit.college, roll_number="rit-low", cgpa=6.0),
        "wrong_branch": factories.make_student(db, college=rit.college, roll_number="rit-me", branch="ME"),
        "backlog": factories.make_student(db, college=rit.college, roll_number="rit-bl", backlogs=2),
        "placed": factories.make_student(db, college=rit.college, roll_number="rit-pl",
                                         placement_status=PlacementStatus.PLACED),
        "eligible2": factories.make_student(db, college=rit.college, roll_number="rit-002", branch="ISE", cgpa=7.2),
    }
    db.commit()
    return s


def _cands(c, auth, r, drive):
    return c.get(f"/api/recruiter/drives/{drive.id}/candidates", headers=auth(r.user))


# --- the boundary --------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/api/students", "/api/companies", "/api/drives", "/api/portal/me", "/api/mentor/me"])
def test_a_recruiter_reaches_nothing_else(make_client, auth, db, rit, path):
    r = make_recruiter(db, rit)
    assert make_client("rit").get(path, headers=auth(r.user)).status_code == 403


def test_only_eligible_unplaced_students_are_listed(make_client, auth, db, rit, setup):
    r = make_recruiter(db, rit)
    out = _cands(make_client("rit"), auth, r, rit.drive).json()
    ids = {c["student_id"] for c in out["candidates"]}
    assert ids == {setup["eligible"].id, setup["eligible2"].id}


def test_candidates_carry_no_contact_details(make_client, auth, db, rit, setup):
    r = make_recruiter(db, rit)
    c = make_client("rit")
    row = _cands(c, auth, r, rit.drive).json()["candidates"][0]
    for banned in ("email", "roll_number", "mobile", "risk_category", "readiness_score"):
        assert banned not in row
    profile = c.get(f"/api/recruiter/drives/{rit.drive.id}/candidates/{setup['eligible'].id}", headers=auth(r.user)).json()
    flat = str(profile)
    assert rit.student.roll_number not in flat and "@" not in flat
    assert profile["academics"]["cgpa"] == 8.5


def test_an_ineligible_students_profile_is_not_found(make_client, auth, db, rit, setup):
    r = make_recruiter(db, rit)
    url = f"/api/recruiter/drives/{rit.drive.id}/candidates/{setup['low_cgpa'].id}"
    assert make_client("rit").get(url, headers=auth(r.user)).status_code == 404


def test_another_companys_drive_is_not_found(make_client, auth, db, rit, setup):
    other = factories.make_drive(db, college=rit.college, company=rit.assigned_company, status=DriveStatus.UPCOMING)
    r = make_recruiter(db, rit)
    db.commit()
    c = make_client("rit")
    assert _cands(c, auth, r, other).status_code == 404
    assert c.post(f"/api/recruiter/drives/{other.id}/shortlist", headers=auth(r.user),
                  json={"student_ids": [setup["eligible"].id]}).status_code == 404
    assert other.id not in {d["id"] for d in c.get("/api/recruiter/drives", headers=auth(r.user)).json()}


def test_a_recruiter_token_is_dead_on_another_college(make_client, auth, db, rit, bmsce, setup):
    r = make_recruiter(db, rit)
    assert make_client("bmsce").get("/api/recruiter/drives", headers=auth(r.user)).status_code == 401


def test_switching_a_recruiter_off_ends_their_session(make_client, auth, db, rit, setup):
    r = make_recruiter(db, rit)
    c = make_client("rit")
    rid = c.get("/api/recruiters", headers=auth(rit.head), params={"company_id": rit.company.id}).json()["recruiters"][0]["id"]
    assert c.put(f"/api/recruiters/{rid}", headers=auth(rit.head), json={"is_active": False}).status_code == 200
    assert c.get("/api/recruiter/drives", headers=auth(r.user)).status_code == 401


# --- shortlisting ----------------------------------------------------------------------


def test_shortlisting_moves_applicants_and_adds_non_applicants(make_client, auth, db, rit, setup):
    db.add(DriveParticipant(drive_id=rit.drive.id, student_id=setup["eligible"].id, source="student"))
    r = make_recruiter(db, rit)
    db.commit()
    c = make_client("rit")
    res = c.post(f"/api/recruiter/drives/{rit.drive.id}/shortlist", headers=auth(r.user), json={
        "student_ids": [setup["eligible"].id, setup["eligible2"].id, setup["low_cgpa"].id, setup["placed"].id]})
    assert res.json() == {"shortlisted": 2, "added_without_applying": 1, "unchanged": 2}
    rows = {p.student_id: p for p in db.query(DriveParticipant).filter(DriveParticipant.drive_id == rit.drive.id)}
    assert set(rows) == {setup["eligible"].id, setup["eligible2"].id}  # the ineligible two were not added
    assert rows[setup["eligible2"].id].source == "recruiter"
    assert all(p.status == ParticipantStatus.SHORTLISTED and p.shortlisted_by_id == r.user_id for p in rows.values())

    # The student sees it in their own tracker.
    apps = c.get("/api/portal/me/applications", headers=auth(setup["eligible2"].user)).json()["applications"]
    assert apps[0]["stage"] == "Shortlisted"
    # And the staff see who did it - on the drive, and in their notifications.
    # (notify swallows its own errors by design, so only checking the row
    # proves it was actually sent.)
    staff_view = c.get(f"/api/drives/{rit.drive.id}/participants", headers=auth(rit.head)).json()
    assert {p["source"] for p in staff_view} == {"student", "recruiter"}
    from app.models.notification import Notification

    note = db.query(Notification).filter(Notification.user_id == rit.head.id,
                                         Notification.type == "drive.recruiter_shortlist").one()
    assert "shortlisted 2 students" in note.title


def test_unshortlisting_only_undoes_the_shortlist(make_client, auth, db, rit, setup):
    applied = DriveParticipant(drive_id=rit.drive.id, student_id=setup["eligible"].id, source="student")
    db.add(applied)
    r = make_recruiter(db, rit)
    db.commit()
    c = make_client("rit")
    ids = [setup["eligible"].id, setup["eligible2"].id]
    c.post(f"/api/recruiter/drives/{rit.drive.id}/shortlist", headers=auth(r.user), json={"student_ids": ids})
    out = c.post(f"/api/recruiter/drives/{rit.drive.id}/unshortlist", headers=auth(r.user), json={"student_ids": ids}).json()
    assert out == {"removed": 1, "reverted": 1}
    db.refresh(applied)
    assert applied.status == ParticipantStatus.REGISTERED


def test_a_recruiter_cannot_touch_later_stages(make_client, auth, db, rit, setup):
    p = DriveParticipant(drive_id=rit.drive.id, student_id=setup["eligible"].id, status=ParticipantStatus.SELECTED)
    db.add(p)
    r = make_recruiter(db, rit)
    db.commit()
    c = make_client("rit")
    ids = {"student_ids": [setup["eligible"].id]}
    assert c.post(f"/api/recruiter/drives/{rit.drive.id}/shortlist", headers=auth(r.user), json=ids).json()["unchanged"] == 1
    c.post(f"/api/recruiter/drives/{rit.drive.id}/unshortlist", headers=auth(r.user), json=ids)
    db.refresh(p)
    assert p.status == ParticipantStatus.SELECTED


def test_a_closed_drive_cannot_be_shortlisted(make_client, auth, db, rit, setup):
    rit.drive.status = DriveStatus.COMPLETED
    r = make_recruiter(db, rit)
    db.commit()
    r2 = make_client("rit").post(f"/api/recruiter/drives/{rit.drive.id}/shortlist", headers=auth(r.user),
                                 json={"student_ids": [setup["eligible"].id]})
    assert r2.status_code == 400


def test_the_shortlist_csv_neutralises_formulas(make_client, auth, db, rit, setup):
    setup["eligible2"].user.full_name = "=HYPERLINK(\"http://evil\")"
    r = make_recruiter(db, rit)
    db.commit()
    c = make_client("rit")
    c.post(f"/api/recruiter/drives/{rit.drive.id}/shortlist", headers=auth(r.user), json={"student_ids": [setup["eligible2"].id]})
    body = c.get(f"/api/recruiter/drives/{rit.drive.id}/shortlist.csv", headers=auth(r.user)).text
    assert "'=HYPERLINK" in body and "\n=HYPERLINK" not in body


# --- inviting --------------------------------------------------------------------------


def test_leadership_invites_a_recruiter(make_client, auth, db, rit):
    r = make_client("rit").post("/api/recruiters", headers=auth(rit.head), json={
        "company_id": rit.company.id, "full_name": "Meera HR", "email": "meera@rit-corp.example", "designation": "TA Lead"})
    assert r.status_code == 201
    assert r.json()["invite"]["url"].startswith("https://rit.")
    rec = db.query(Recruiter).one()
    assert rec.user.role == UserRole.RECRUITER and rec.company_id == rit.company.id


def test_an_officer_invites_only_for_their_own_companies(make_client, auth, rit):
    c = make_client("rit")
    body = {"full_name": "A Recruiter", "email": "a@example.com"}
    assert c.post("/api/recruiters", headers=auth(rit.officer_user), json={**body, "company_id": rit.company.id}).status_code == 404
    assert c.post("/api/recruiters", headers=auth(rit.officer_user),
                  json={**body, "company_id": rit.assigned_company.id}).status_code == 201


def test_a_coordinator_cannot_invite(make_client, auth, rit):
    r = make_client("rit").post("/api/recruiters", headers=auth(rit.coordinator), json={
        "company_id": rit.company.id, "full_name": "A B", "email": "ab@example.com"})
    assert r.status_code == 403


def test_recruiters_are_not_made_from_people(make_client, auth, rit):
    r = make_client("rit").post("/api/users", headers=auth(rit.head), json={
        "email": "x@example.com", "full_name": "X Y", "role": "recruiter"})
    assert r.status_code == 400


def test_another_colleges_company_cannot_get_a_recruiter(make_client, auth, rit, bmsce):
    r = make_client("rit").post("/api/recruiters", headers=auth(rit.head), json={
        "company_id": bmsce.company.id, "full_name": "A B", "email": "ab@example.com"})
    assert r.status_code == 404
