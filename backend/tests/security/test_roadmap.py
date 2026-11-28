"""The semester-wise roadmap.

A student sees their college's own curriculum when it has one, and otherwise
a typical one that says it is typical; courses are mapped to the six areas;
the profile counts only semesters reached; milestones tick from what the
student has actually done; and only a college's leadership and department
coordinators change its curriculum, never another college's.
"""

import pytest

from app.models.achievement import Achievement
from app.models.curriculum import CurriculumCourse
from app.services import roadmap
from tests.security.test_independent_students import _verified, outbox  # noqa: F401 - fixture

URL = "/api/portal/me/roadmap"


@pytest.mark.parametrize("name,expected", [
    ("Programming Lab", {"programming", "lab"}),
    ("Data Structures", {"programming", "problem_solving"}),
    ("Universal Human Values and Ethics", {"critical_thinking"}),
    ("Design Thinking and Innovation", {"creativity"}),
    ("Engineering Physics", {"theory"}),
    ("Something Unusual", {"theory"}),
])
def test_courses_are_mapped_to_areas(name, expected):
    assert set(roadmap.classify(name)) == expected


def test_a_typical_curriculum_says_so(make_client, auth, db, rit):
    rit.student.programme, rit.student.branch, rit.student.semester = "B.Tech", "Computer Science", 3
    db.commit()
    r = make_client("rit").get(URL, headers=auth(rit.student.user)).json()
    assert r["source"] == "template" and "typical" in r["label"]
    assert r["total"] == 8 and r["current"] == 3
    assert [s["status"] for s in r["semesters"][:4]] == ["done", "done", "current", "ahead"]
    assert any(c["name"] == "Data Structures" for c in r["semesters"][2]["courses"])
    # The profile counts semesters 1-3 only: machine learning (semester 7) adds nothing yet.
    assert r["profile_upto"] == 3 and {p["area"] for p in r["profile"]} == set(roadmap.AREAS)


def test_the_colleges_own_curriculum_wins(make_client, auth, db, rit, bmsce):
    rit.student.programme, rit.student.branch, rit.student.semester = "B.Tech", "CSE", 1
    db.commit()
    db.add_all([
        CurriculumCourse(college_id=rit.college.id, programme="B.Tech", branch="", semester=1, name="RIT Maths", areas=["problem_solving"]),
        CurriculumCourse(college_id=rit.college.id, programme="B.Tech", branch="CSE", semester=1, name="RIT Coding", areas=["programming"]),
        CurriculumCourse(college_id=rit.college.id, programme="B.Tech", branch="ECE", semester=1, name="RIT Circuits", areas=["theory"]),
        CurriculumCourse(college_id=bmsce.college.id, programme="B.Tech", branch="", semester=1, name="BMS Maths", areas=["theory"]),
    ])
    db.commit()
    r = make_client("rit").get(URL, headers=auth(rit.student.user)).json()
    assert r["source"] == "college"
    assert {c["name"] for c in r["semesters"][0]["courses"]} == {"RIT Maths", "RIT Coding"}


def test_milestones_tick_from_what_the_student_did(make_client, auth, db, rit):
    rit.student.programme = "MBA"
    db.commit()
    db.add(Achievement(student_id=rit.student.id, college_id=rit.college.id, kind="internship", title="Summer intern",
                       status="unreviewed"))
    db.add(Achievement(student_id=rit.student.id, college_id=rit.college.id, kind="project", title="Fake", url="https://x.example",
                       status="rejected"))
    db.commit()
    r = make_client("rit").get(URL, headers=auth(rit.student.user)).json()
    stones = {m["title"]: m["done"] for s in r["stages"] for m in s["milestones"]}
    assert stones["Do an internship"] is True
    assert stones["Record your first achievement"] is True
    assert stones["Build a project and share its link (GitHub or similar)"] is False  # rejected doesn't count
    assert r["total"] == 4 and r["label"].startswith("MBA")


def test_an_unknown_programme_still_gets_milestones(make_client, db, outbox):  # noqa: F811
    c, h = _verified(make_client, outbox, db)  # signs up with B.Com
    r = c.get(URL, headers=h).json()
    assert r["source"] == "template" and r["label"].startswith("B.Com")
    from tests.security.test_independent_students import SIGNUP
    assert SIGNUP["programme"] == "B.Com"


def test_only_editors_change_the_curriculum(make_client, auth, db, rit, bmsce):
    c = make_client("rit")
    body = {"programme": "B.Tech", "branch": "", "semester": 1, "name": "Programming for Problem Solving"}
    assert c.post("/api/curriculum-courses", headers=auth(rit.officer_user), json=body).status_code == 403
    assert c.post("/api/curriculum-courses", headers=auth(rit.student.user), json=body).status_code == 403
    made = c.post("/api/curriculum-courses", headers=auth(rit.coordinator), json=body)
    assert made.status_code == 201 and set(made.json()["areas"]) == {"problem_solving", "programming"}
    cid = made.json()["id"]
    other = make_client("bmsce")
    assert other.put(f"/api/curriculum-courses/{cid}", headers=auth(bmsce.head), json=body).status_code == 404
    assert other.delete(f"/api/curriculum-courses/{cid}", headers=auth(bmsce.head)).status_code == 404
    listed = c.get("/api/curriculum-courses", params={"programme": "B.Tech"}, headers=auth(rit.officer_user)).json()
    assert [x["name"] for x in listed["courses"]] == ["Programming for Problem Solving"] and listed["can_edit"] is False
    assert c.post("/api/curriculum-courses", headers=auth(rit.head), json={**body, "areas": ["astrology"]}).status_code == 422


def test_a_template_starts_an_empty_programme_only(make_client, auth, db, rit):
    c, h = make_client("rit"), auth(rit.head)
    r = c.post("/api/curriculum-courses/template", headers=h, json={"programme": "MBA", "branch": "", "template": "mba"})
    assert r.status_code == 201 and r.json()["added"] == sum(len(v) for v in roadmap.TEMPLATES["mba"]["courses"].values())
    again = c.post("/api/curriculum-courses/template", headers=h, json={"programme": "MBA", "branch": "", "template": "mba"})
    assert again.status_code == 409


# --- Students' own courses -----------------------------------------------------------------

from app.models.curriculum import StudentCourse  # noqa: E402


def test_a_students_own_courses_replace_the_typical_ones(make_client, auth, db, rit):
    rit.student.programme, rit.student.branch = "B.Tech", "Computer Science"
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"{URL}/courses", headers=h, json={"semester": 1, "names": ["Programming in Python", " ", "Python Lab"]})
    assert r.status_code == 201
    got = r.json()
    assert got["source"] == "student" and got["own_count"] == 2
    first = got["semesters"][0]["courses"]
    assert [x["name"] for x in first] == ["Programming in Python", "Python Lab"] and all(x["mine"] for x in first)
    assert "lab" in first[1]["areas"]
    cid = first[0]["id"]
    edited = c.put(f"{URL}/courses/{cid}", headers=h, json={"areas": ["programming", "creativity"], "semester": 2}).json()
    moved = edited["semesters"][1]["courses"][0]
    assert moved["name"] == "Programming in Python" and moved["areas"] == ["creativity", "programming"]
    assert c.put(f"{URL}/courses/{cid}", headers=h, json={"areas": ["astrology"]}).status_code == 422
    left = c.delete(f"{URL}/courses/{cid}", headers=h).json()
    assert left["own_count"] == 1


def test_own_courses_join_the_colleges_curriculum(make_client, auth, db, rit):
    rit.student.programme, rit.student.branch = "B.Tech", "CSE"
    db.add(CurriculumCourse(college_id=rit.college.id, programme="B.Tech", branch="", semester=5, name="Compiler Design",
                            areas=["theory"]))
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"{URL}/courses", headers=h, json={"semester": 5, "names": ["Elective: Blockchain"]}).json()
    assert r["source"] == "college"
    sem5 = r["semesters"][4]["courses"]
    assert {(x["name"], x["mine"]) for x in sem5} == {("Compiler Design", False), ("Elective: Blockchain", True)}


def test_starting_from_the_typical_list_and_privacy(make_client, auth, db, rit, bmsce):
    rit.student.programme = "MBA"
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"{URL}/courses/template", headers=h)
    assert r.status_code == 201 and r.json()["source"] == "student"
    assert r.json()["own_count"] == sum(len(v) for v in roadmap.TEMPLATES["mba"]["courses"].values())
    assert c.post(f"{URL}/courses/template", headers=h).status_code == 409
    mine = db.query(StudentCourse).filter_by(student_id=rit.student.id).first()
    other, oh = make_client("bmsce"), auth(bmsce.student.user)
    assert other.put(f"{URL}/courses/{mine.id}", headers=oh, json={"name": "Hacked"}).status_code == 404
    assert other.delete(f"{URL}/courses/{mine.id}", headers=oh).status_code == 404
    assert other.get(URL, headers=oh).json()["own_count"] == 0


def test_a_programme_without_a_template_can_still_be_entered(make_client, db, outbox):  # noqa: F811
    c, h = _verified(make_client, outbox, db)
    c.post(f"{URL}/courses", headers=h, json={"semester": 1, "names": ["Microeconomics"]})
    r = c.get(URL, headers=h).json()
    assert r["source"] == "student" and r["semesters"][0]["courses"][0]["name"] == "Microeconomics"


def test_one_semester_entered_does_not_shrink_the_roadmap(make_client, auth, db, rit):
    rit.student.programme = None
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"{URL}/courses", headers=h, json={"semester": 1, "names": ["Programming in C"]}).json()
    assert r["total"] == 8 and r["semesters"][0]["stage"] == "foundation"
    rit.student.programme = "MBA"
    db.commit()
    assert c.get(URL, headers=h).json()["total"] == 4
