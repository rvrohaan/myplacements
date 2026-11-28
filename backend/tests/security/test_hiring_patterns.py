"""Hiring patterns: a company's published bar and its history at the student's
own college, by placement year, as counts only - and never another college's."""

from datetime import datetime

from app.models.company import CompanyRole
from app.models.drive import DriveParticipant, DriveStatus, ParticipantStatus
from app.services.hiring_patterns import placement_year
from tests import factories

URL = "/api/portal/me/hiring-patterns"


def test_placement_years_run_june_to_may():
    assert placement_year(datetime(2026, 3, 1)) == "2025-26"
    assert placement_year(datetime(2026, 6, 1)) == "2026-27"


def test_history_and_published_bar(make_client, auth, db, rit):
    s = rit.student
    s.cgpa, s.backlogs, s.branch = 7.5, 0, "CSE"
    rit.company.min_cgpa, rit.company.preferred_branches = 7.0, "CSE, ECE"
    rit.drive.drive_date, rit.drive.min_cgpa, rit.drive.ctc_offered = datetime(2025, 9, 1), 7.0, 6.5
    rit.drive.eligible_branches = "CSE"
    older = factories.make_drive(db, college=rit.college, company=rit.company, job_role="Analyst",
                                 drive_date=datetime(2024, 8, 1), min_cgpa=8.0, ctc_offered=5.0, eligible_branches="CSE,IT")
    factories.make_drive(db, college=rit.college, company=rit.company, drive_date=datetime(2024, 10, 1),
                         status=DriveStatus.CANCELLED)
    others = [factories.make_student(db, college=rit.college, roll_number=f"rit-x{i}") for i in range(3)]
    db.add_all([
        DriveParticipant(drive_id=rit.drive.id, student_id=others[0].id, status=ParticipantStatus.SELECTED),
        DriveParticipant(drive_id=rit.drive.id, student_id=others[1].id, status=ParticipantStatus.REJECTED),
        DriveParticipant(drive_id=older.id, student_id=others[2].id, status=ParticipantStatus.SELECTED),
        CompanyRole(company_id=rit.company.id, college_id=rit.college.id, title="SDE Intern", role_type="internship",
                    status="open", min_cgpa=8.0, max_backlogs=0, eligible_branches="All"),
        CompanyRole(company_id=rit.company.id, college_id=rit.college.id, title="Old role", status="closed"),
    ])
    db.commit()

    r = make_client("rit").get(f"{URL}/{rit.company.id}", headers=auth(s.user))
    assert r.status_code == 200
    got = r.json()
    assert [y["year"] for y in got["history"]] == ["2025-26", "2024-25"]   # the cancelled drive isn't there
    latest = got["history"][0]
    assert latest["applied"] == 2 and latest["selected"] == 1 and latest["ctc"] == {"min": 6.5, "max": 6.5}
    assert latest["cgpa_cutoff"] == {"min": 7.0, "max": 7.0} and latest["branches"] == ["CSE"]
    assert got["history"][1]["roles"] == ["Analyst"] and got["history"][1]["branches"] == ["CSE", "IT"]
    assert got["selected_total"] == 2
    assert got["you"] == {"cgpa": 7.5, "drives_with_cutoff": 2, "cleared": 1}
    assert [x["ok"] for x in got["published"]["company"]] == [True, True]
    [role] = got["published"]["roles"]
    assert role["title"] == "SDE Intern" and [c["ok"] for c in role["criteria"]] == [False, True, True]
    assert "student_id" not in str(got) and "rit-x" not in str(got)       # counts only


def test_another_colleges_company_is_not_found(make_client, auth, rit, bmsce):
    assert make_client("rit").get(f"{URL}/{bmsce.company.id}", headers=auth(rit.student.user)).status_code == 404
    assert make_client("rit").get(f"{URL}/{rit.company.id}", headers=auth(rit.officer_user)).status_code in (401, 403)
