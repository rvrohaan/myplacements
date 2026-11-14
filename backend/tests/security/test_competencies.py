"""The college competency framework.

What matters: a college's roles change readiness for that college and nobody
else; a standard role can be customised, hidden and restored; only the people
who own programmes can edit; a role meant for one programme is not pushed at
students on another.
"""

from app.services import competencies, readiness
from tests import factories

PHARMACIST = {
    "name": "Production Pharmacist",
    "programmes": ["B.Pharm"],
    "title_keywords": ["pharmacist"],
    "requirements": [
        {"label": "GMP", "aliases": ["gmp", "good manufacturing practice"], "weight": 1},
        {"label": "Quality control", "aliases": ["qc", "quality control", "hplc"], "weight": 0.8},
    ],
}


def _add(c, auth, user, body=PHARMACIST):
    r = c.post("/api/competencies", headers=auth(user), json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_a_college_role_drives_readiness_for_that_college_only(make_client, auth, db, rit, bmsce):
    _add(make_client("rit"), auth, rit.head)
    reqs, source = readiness.requirements_for(db, role="Pharmacist - Production", college_id=rit.college.id)
    assert [r.label for r in reqs] == ["GMP", "Quality control"]
    assert source == "your college's Production Pharmacist profile"
    # Another college has not defined it, and the standard catalogue does not know it.
    assert readiness.requirements_for(db, role="Pharmacist - Production", college_id=bmsce.college.id)[0] == []


def test_customising_a_standard_role_and_restoring_it(make_client, auth, db, rit):
    c = make_client("rit")
    row = _add(c, auth, rit.head, {"name": "software developer", "requirements": [
        {"label": "Rust", "aliases": ["rust"], "weight": 1}]})
    # Keeps the catalogue spelling, so title rules still find it.
    assert row["name"] == "Software Developer" and row["source"] == "customised"
    reqs, source = readiness.requirements_for(db, role="SDE Intern", college_id=rit.college.id)
    assert [r.label for r in reqs] == ["Rust"] and source.startswith("your college's")

    assert c.delete(f"/api/competencies/{row['id']}", headers=auth(rit.head)).status_code == 204
    reqs, source = readiness.requirements_for(db, role="SDE Intern", college_id=rit.college.id)
    assert "Data structures & algorithms" in [r.label for r in reqs]
    assert source == "the standard Software Developer profile"


def test_hiding_a_standard_role(make_client, auth, db, rit):
    _add(make_client("rit"), auth, rit.head, {"name": "Electrical Engineer", "active": False})
    names = [r["name"] for r in competencies.effective(db, rit.college.id)]
    assert "Electrical Engineer" not in names and "Software Developer" in names
    assert readiness.requirements_for(db, role="Electrical Engineer", college_id=rit.college.id)[0] == []


def test_roles_are_offered_by_programme(make_client, auth, db, rit):
    _add(make_client("rit"), auth, rit.head)
    rit.student.programme = "B.Tech"
    db.commit()
    h = auth(rit.student.user)
    offered = make_client("rit").get("/api/portal/me/career", headers=h).json()["catalogue_roles"]
    assert "Production Pharmacist" not in offered and "Software Developer" in offered

    rit.student.programme = "b.pharm"
    db.commit()
    offered = make_client("rit").get("/api/portal/me/career", headers=h).json()["catalogue_roles"]
    assert "Production Pharmacist" in offered


def test_only_programme_owners_edit(make_client, auth, rit):
    c = make_client("rit")
    assert c.post("/api/competencies", headers=auth(rit.officer_user), json=PHARMACIST).status_code == 403
    assert c.get("/api/competencies", headers=auth(rit.officer_user)).json()["can_edit"] is False
    assert c.post("/api/competencies", headers=auth(rit.coordinator), json=PHARMACIST).status_code == 201
    assert c.get("/api/competencies", headers=auth(rit.student.user)).status_code == 403


def test_another_college_cannot_touch_my_roles(make_client, auth, rit, bmsce):
    row = _add(make_client("rit"), auth, rit.head)
    c = make_client("bmsce")
    assert c.put(f"/api/competencies/{row['id']}", headers=auth(bmsce.head), json=PHARMACIST).status_code == 404
    assert c.delete(f"/api/competencies/{row['id']}", headers=auth(bmsce.head)).status_code == 404
    names = [r["name"] for r in c.get("/api/competencies", headers=auth(bmsce.head)).json()["roles"]]
    assert "Production Pharmacist" not in names


def test_bad_requirements_are_refused_with_a_reason(make_client, auth, rit):
    c, h = make_client("rit"), auth(rit.head)
    for reqs, word in (
        ([{"label": "GMP", "aliases": [], "weight": 1}], "at least one skill"),
        ([{"label": "GMP", "aliases": ["gmp"], "weight": 3}], "between 0.1 and 1"),
        ([{"label": "GMP", "aliases": ["gmp"]}, {"label": "gmp", "aliases": ["x"]}], "twice"),
        ([], "at least one competency"),
    ):
        r = c.post("/api/competencies", headers=h, json={**PHARMACIST, "requirements": reqs})
        assert r.status_code == 422 and word in r.json()["detail"], (word, r.text)
    _add(c, auth, rit.head)
    assert c.post("/api/competencies", headers=h, json=PHARMACIST).status_code == 409


def test_programme_and_semester_on_the_student_record(make_client, auth, db, rit):
    c = make_client("rit")
    r = c.put(f"/api/students/{rit.student.id}", headers=auth(rit.head),
              json={"programme": "MBA", "semester": 3})
    assert r.status_code == 200 and (r.json()["programme"], r.json()["semester"]) == ("MBA", 3)
    assert c.put(f"/api/students/{rit.student.id}", headers=auth(rit.head),
                 json={"semester": 14}).status_code == 422
    other = factories.make_student(db, college=rit.college, roll_number="rit-009")
    other.programme = "MBA"
    db.commit()
    assert c.get("/api/competencies", headers=auth(rit.head)).json()["programmes"] == ["MBA"]
