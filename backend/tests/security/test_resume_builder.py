"""The resume builder.

A first-semester student must start from a pre-filled draft, not a blank page;
the resume must stay *living* - an achievement added later is on it without
re-saving, a rejected one never is, a hidden one stays off; the PDF is real;
"use as my resume" makes it the file drive applications send; and snapshots
are each student's own.
"""

from datetime import date

from app.core.config import settings
from app.models.achievement import Achievement
from app.models.resume import ResumeSnapshot
from app.services import resume_builder as builder
from tests.security.test_independent_students import _verified, outbox  # noqa: F401 - fixture

URL = "/api/portal/me/resume-builder"


def _ach(db, student, title, kind="project", status="unreviewed", **kw):
    a = Achievement(student_id=student.id, college_id=student.college_id, kind=kind, title=title,
                    status=status, **kw)
    db.add(a)
    db.commit()
    return a


def test_a_first_draft_is_prefilled_from_the_profile(make_client, auth, db, rit):
    rit.student.programme, rit.student.cgpa = "B.E.", 8.4
    db.commit()
    r = make_client("rit").get(URL, headers=auth(rit.student.user)).json()
    edu = r["content"]["education"][0]
    assert edu["institution"] == rit.college.name and edu["degree"] == "B.E." and edu["score"] == "CGPA 8.4"
    assert r["content"]["contact"]["email"] == rit.student.user.email
    assert r["resume"]["name"] == rit.student.user.full_name


def test_achievements_are_read_live_minus_rejected_and_hidden(make_client, auth, db, rit):
    c, h = make_client("rit"), auth(rit.student.user)
    kept = _ach(db, rit.student, "Chat app", description="Built with FastAPI", start_date=date(2026, 1, 1))
    hidden = _ach(db, rit.student, "Old todo app")
    _ach(db, rit.student, "Fake internship", kind="internship", status="rejected")
    content = c.get(URL, headers=h).json()["content"]
    content["hidden"] = [hidden.id]
    saved = c.put(URL, headers=h, json=content).json()
    titles = [i["title"] for s in saved["resume"]["sections"] for i in s.get("items", [])]
    assert titles == ["Chat app"]
    assert {a["title"]: a["included"] for a in saved["achievements"]} == {"Chat app": True, "Old todo app": False}

    _ach(db, rit.student, "AWS Cloud Practitioner", kind="certification", organisation="AWS")
    later = c.get(URL, headers=h).json()["resume"]["sections"]
    assert [s["title"] for s in later if s.get("items")] == ["Projects", "Certifications"]
    assert kept.id in [i["id"] for s in later for i in s.get("items", [])]


def test_the_draft_is_validated(make_client, auth, rit):
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.put(URL, headers=h, json={"summary": "x" * 1300}).status_code == 422
    r = c.put(URL, headers=h, json={"skills": [{"group": "Languages", "items": ["Python", " python ", "", "Go"]}],
                                    "section_order": ["skills", "nonsense", "education"]}).json()
    assert r["content"]["skills"][0]["items"] == ["Python", "python", "Go"]
    assert r["content"]["section_order"][:2] == ["skills", "education"]
    assert "nonsense" not in r["content"]["section_order"]


def test_the_pdf_is_real_and_becomes_the_application_resume(make_client, auth, db, rit, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    _ach(db, rit.student, "Chat app <with> & ampersands")
    c, h = make_client("rit"), auth(rit.student.user)
    pdf = c.get(f"{URL}/pdf", headers=h)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF") and "_Resume.pdf" in pdf.headers["content-disposition"]
    used = c.post(f"{URL}/use", headers=h).json()
    db.refresh(rit.student)
    assert rit.student.resume_url == used["resume_url"]
    assert (tmp_path / "resumes" / used["resume_url"].rsplit("/", 1)[-1]).read_bytes().startswith(b"%PDF")


def test_snapshots_are_per_semester_and_private(make_client, auth, db, rit, bmsce):
    rit.student.semester = 3
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.get(URL, headers=h).json()["snapshot_due"] is True
    r = c.post(f"{URL}/snapshots", headers=h, json={}).json()
    assert r["snapshot_due"] is False and r["snapshots"][0]["label"] == "Semester 3"
    sid = r["snapshots"][0]["id"]
    assert c.get(f"{URL}/snapshots/{sid}/pdf", headers=h).content.startswith(b"%PDF")
    other = make_client("bmsce")
    assert other.get(f"{URL}/snapshots/{sid}/pdf", headers=auth(bmsce.student.user)).status_code == 404
    assert other.delete(f"{URL}/snapshots/{sid}", headers=auth(bmsce.student.user)).status_code == 404
    assert c.delete(f"{URL}/snapshots/{sid}", headers=h).status_code == 204
    assert db.query(ResumeSnapshot).count() == 0


def test_old_snapshots_are_pruned(db, rit):
    for i in range(builder.MAX_SNAPSHOTS + 3):
        builder.snapshot(db, rit.student, f"v{i}")
    assert db.query(ResumeSnapshot).filter_by(student_id=rit.student.id).count() == builder.MAX_SNAPSHOTS


def test_a_student_with_no_college_builds_one_too(make_client, db, outbox):  # noqa: F811
    c, h = _verified(make_client, outbox, db)
    r = c.get(URL, headers=h).json()
    assert r["content"]["education"][0]["institution"] == ""
    assert c.get(f"{URL}/pdf", headers=h).content.startswith(b"%PDF")


def test_staff_cannot_use_it(make_client, auth, rit):
    assert make_client("rit").get(URL, headers=auth(rit.head)).status_code == 403


# --- Role-specific versions (Premium) ------------------------------------------------

from app.models.coach import CoachUsage  # noqa: E402
from app.models.resume import RoleResume  # noqa: E402
from app.services import coach_ai, role_resume  # noqa: E402

AI_ANSWER = {
    "headline": "Backend developer in the making",
    "summary": "CSE student focused on APIs.",
    "skills": [{"group": "Backend", "items": ["Python", "Kubernetes", "SQL"]}],
    "include": [],  # filled per test
    "descriptions": {},
    "section_order": ["summary", "skills", "project", "education"],
    "changes": ["Led with backend projects"],
    "gaps": ["System design"],
}


def test_tailoring_never_adds_what_the_student_lacks():
    base = {"headline": "", "summary": "", "skills": [{"group": "Skills", "items": ["Python", "SQL"]}],
            "section_order": list(builder.SECTIONS)}
    ai = {**AI_ANSWER, "include": [2, 99, "1", "x"], "descriptions": {"2": "Built a REST API", "3": "Not included", "99": "Invented"}}
    content, notes = role_resume.apply(base, ai, achievement_ids=[1, 2, 3], known={"python": "Python", "sql": "SQL"})
    assert content["achievement_order"] == [2, 1] and content["hidden"] == [3]
    assert content["descriptions"] == {"2": "Built a REST API"}
    assert content["skills"] == [{"group": "Backend", "items": ["Python", "SQL"]}]
    assert notes["gaps"] == ["System design", "Kubernetes"]
    assert content["section_order"][:4] == ["summary", "skills", "project", "education"]
    assert set(content["section_order"]) == set(builder.SECTIONS)


def test_free_students_cannot_tailor_and_spend_nothing(make_client, auth, db, rit, monkeypatch):
    called = []
    monkeypatch.setattr(coach_ai, "tailor_resume", lambda **kw: called.append(1) or AI_ANSWER)
    r = make_client("rit").post(f"{URL}/roles", headers=auth(rit.student.user), json={"role": "Backend Developer"})
    assert r.status_code == 402 and "aren't included in the Free plan" in r.json()["detail"]
    assert "Premium includes 5 a month" in r.json()["detail"] and not called


def test_a_tailored_version_is_stored_counted_and_printable(make_client, auth, db, rit, gold, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    api_proj = _ach(db, rit.student, "REST API", skills=["Python"], description="An API")
    _ach(db, rit.student, "Poetry blog")
    seen = {}

    def fake(**kw):
        seen.update(kw)
        return {**AI_ANSWER, "include": [api_proj.id], "descriptions": {str(api_proj.id): "Designed a REST API in Python"}}

    monkeypatch.setattr(coach_ai, "tailor_resume", fake)
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(f"{URL}/roles", headers=h, json={"role": "Backend Developer", "company": "Zoho"})
    assert r.status_code == 201, r.text
    view = r.json()
    assert view["variant"]["role"] == "Backend Developer" and view["variant"]["notes"]["gaps"][0] == "System design"
    items = [i for s in view["resume"]["sections"] for i in s.get("items", [])]
    assert [(i["title"], i["description"]) for i in items] == [("REST API", "Designed a REST API in Python")]
    assert {a["title"] for a in seen["achievements"]} == {"REST API", "Poetry blog"}
    assert db.query(CoachUsage).filter_by(student_id=rit.student.id, kind="role_resume").one().count == 1

    rid = view["variant"]["id"]
    base = c.get(URL, headers=h).json()
    assert base["roles"][0]["id"] == rid and base["role_access"]["limit"] == 20
    assert {i["title"] for s in base["resume"]["sections"] for i in s.get("items", [])} == {"REST API", "Poetry blog"}
    assert c.get(f"{URL}/roles/{rid}/pdf", headers=h).content.startswith(b"%PDF")
    assert c.post(f"{URL}/roles/{rid}/use", headers=h).json()["resume_url"].endswith(".pdf")


def test_a_failed_tailoring_spends_nothing(make_client, auth, db, rit, gold, monkeypatch):
    def broken(**kw):
        raise coach_ai.CoachUnavailable("The AI coach could not be reached. Please try again.")

    monkeypatch.setattr(coach_ai, "tailor_resume", broken)
    r = make_client("rit").post(f"{URL}/roles", headers=auth(rit.student.user), json={"role": "Backend Developer"})
    assert r.status_code == 503
    assert db.query(RoleResume).count() == 0
    assert not db.query(CoachUsage).filter_by(student_id=rit.student.id, kind="role_resume").first()


def test_role_versions_are_private(make_client, auth, db, rit, bmsce):
    row = RoleResume(student_id=rit.student.id, role="Analyst", content=builder.load(db, rit.student))
    db.add(row)
    db.commit()
    other, h = make_client("bmsce"), auth(bmsce.student.user)
    for call in (other.get(f"{URL}/roles/{row.id}", headers=h), other.get(f"{URL}/roles/{row.id}/pdf", headers=h),
                 other.put(f"{URL}/roles/{row.id}", headers=h, json={}), other.delete(f"{URL}/roles/{row.id}", headers=h),
                 other.post(f"{URL}/roles/{row.id}/use", headers=h)):
        assert call.status_code == 404
