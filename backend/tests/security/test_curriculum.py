"""The curriculum-gap report.

Demand is counted in companies, not roles; a declined lead or a stale drive
says nothing about today's employers; a skill only the student claims is a
different gap from a missing one; and the report is the college's own -
another college's employers and students never enter it, and a department
coordinator sees their department only.
"""

from datetime import datetime, timedelta

import pytest

from app.models.achievement import Achievement
from app.models.company import CompanyRole
from app.models.student_skill import STUDENT, TRAINING, StudentSkill
from app.models.user import UserRole
from app.services import curriculum
from tests import factories

GAPS = "/api/curriculum/gaps"


@pytest.fixture
def kle(db):
    college = factories.make_college(db, code="kle", name="KLE")
    principal = factories.make_user(db, college=college, role=UserRole.PRINCIPAL)
    acme = factories.make_company(db, college=college, name="Acme")
    globex = factories.make_company(db, college=college, name="Globex")
    db.add_all([
        CompanyRole(company_id=acme.id, title="Data Analyst", skills="SQL, Excel", status="open"),
        CompanyRole(company_id=acme.id, title="BI Developer", skills="SQL, Power BI", status="open"),
        CompanyRole(company_id=globex.id, title="Analyst", skills="SQL", status="on_hold"),
        CompanyRole(company_id=globex.id, title="Old role", skills="COBOL", status="closed"),
    ])
    db.commit()
    return college, principal, acme, globex


def _student(db, college, branch="CSE", skills=(), **kw):
    s = factories.make_student(db, college=college, branch=branch, **kw)
    for label, source in skills:
        db.add(StudentSkill(student_id=s.id, skill=label.lower(), label=label, source=source))
    db.commit()
    return s


def _row(report, skill):
    return next(r for r in report["skills"] if r["skill"].lower() == skill.lower())


def test_demand_counts_companies_not_roles(db, kle):
    college, *_ = kle
    _student(db, college)
    report = curriculum.report(db, college.id)
    sql = _row(report, "SQL")
    assert (sql["companies"], sql["roles"], sql["company_names"]) == (2, 3, ["Acme", "Globex"])
    assert _row(report, "Excel")["companies"] == 1
    assert not any(r["skill"].lower() == "cobol" for r in report["skills"])  # closed role


def test_a_claim_is_a_different_gap_from_nothing(db, kle):
    college, *_ = kle
    _student(db, college, skills=[("SQL", TRAINING)])
    _student(db, college, skills=[("SQL", STUDENT)])
    _student(db, college)
    verified = _student(db, college)
    db.add(Achievement(student_id=verified.id, kind="project", title="Sales dashboard", skills=["SQL"],
                       source="student", status="verified"))
    db.commit()
    sql = _row(curriculum.report(db, college.id), "SQL")
    assert sql["counts"] == {"verified": 2, "college": 0, "self": 1, "missing": 1}
    assert sql["pct"]["missing"] == 25


def test_ranked_by_demand_times_shortfall(db, kle):
    college, *_ = kle
    # Everyone lacks everything: SQL (2 companies) outranks Excel and Power BI (1 each).
    _student(db, college)
    skills = [r["skill"].lower() for r in curriculum.report(db, college.id)["skills"]]
    assert skills[0] == "sql"


def test_declined_leads_and_stale_drives_are_not_demand(db, kle):
    college, _, acme, _ = kle
    _student(db, college)
    lead = factories.make_company(db, college=college, name="Declined Lead")
    lead.review_status = "declined"
    db.add(CompanyRole(company_id=lead.id, title="Rust Dev", skills="Rust", status="open"))
    factories.make_drive(db, college=college, company=acme, job_role="Old drive",
                         drive_date=datetime.utcnow() - timedelta(days=500), job_description="Fortran")
    db.commit()
    skills = {r["skill"].lower() for r in curriculum.report(db, college.id)["skills"]}
    assert "rust" not in skills


def test_filters_and_the_department_breakdown(db, kle):
    college, *_ = kle
    _student(db, college, branch="CSE", batch_year=2026, skills=[("SQL", TRAINING)])
    _student(db, college, branch="Mech", batch_year=2026)
    _student(db, college, branch="Mech", batch_year=2027)
    report = curriculum.report(db, college.id, batch_year=2026)
    assert report["cohort"]["students"] == 2
    rows = {r["branch"]: r for r in report["by_branch"]["rows"]}
    i = [s.lower() for s in report["by_branch"]["skills"]].index("sql")
    assert rows["CSE"]["missing_pct"][i] == 0 and rows["Mech"]["missing_pct"][i] == 100
    assert curriculum.report(db, college.id, branch="mech")["cohort"]["students"] == 2


def test_another_colleges_world_stays_out(make_client, auth, db, kle, rit):
    college, principal, *_ = kle
    _student(db, college)
    other = factories.make_company(db, college=rit.college, name="Initech")
    db.add(CompanyRole(company_id=other.id, title="Go Dev", skills="Golang", status="open"))
    db.commit()
    r = make_client("kle").get(GAPS, headers=auth(principal))
    assert r.status_code == 200
    assert r.json()["cohort"]["students"] == 1
    assert "golang" not in {s["skill"].lower() for s in r.json()["skills"]}
    assert make_client("rit").get(GAPS, headers=auth(principal)).status_code == 401


def test_who_can_read_it(make_client, auth, db, kle):
    college, principal, *_ = kle
    _student(db, college, branch="CSE")
    _student(db, college, branch="Mech")
    c = make_client("kle")
    coordinator = factories.make_user(db, college=college, role=UserRole.DEPARTMENT_COORDINATOR, department="Mech")
    r = c.get(GAPS, headers=auth(coordinator), params={"branch": "CSE"})
    assert r.status_code == 200 and r.json()["cohort"]["branch"] == "Mech" and r.json()["locked_branch"] == "Mech"
    officer = factories.make_user(db, college=college, role=UserRole.PLACEMENT_OFFICER)
    assert c.get(GAPS, headers=auth(officer)).status_code == 403
    student = _student(db, college)
    assert c.get(GAPS, headers=auth(student.user)).status_code == 403
    assert c.get(GAPS, headers=auth(principal)).json()["filters"]["branches"] == ["CSE", "Mech"]
