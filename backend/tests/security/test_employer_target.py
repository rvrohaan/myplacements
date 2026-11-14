"""Target an employer: work back from a company's role to what to do today.

The analysis must read the employer's own role, never leak another college's
companies or an unreviewed lead, rank an eligibility miss above study, and a
target and a plan aimed at the employer must carry it through.
"""

from app.models.company import CompanyRole
from app.services import coach_ai, skills
from tests import factories


def _role(db, company, **kw):
    r = CompanyRole(company_id=company.id, title=kw.pop("title", "Software Engineer"),
                    skills=kw.pop("skills", "Python, SQL, Docker"), status=kw.pop("status", "open"), **kw)
    db.add(r)
    db.commit()
    return r


def test_the_gap_analysis_reads_the_employers_role(make_client, auth, db, rit):
    role = _role(db, rit.company)
    skills.record(db, rit.student, "Python", source="student")
    db.commit()
    out = make_client("rit").get(f"/api/portal/me/employers/{rit.company.id}",
                                 headers=auth(rit.student.user), params={"role_id": role.id}).json()
    assert out["role"]["title"] == "Software Engineer"
    assert out["requirements_source"] == f"{rit.company.name}'s posting for this role"
    assert [h["skill"] for h in out["have"]] == ["python"] and out["have"][0]["backing"] == "your own word"
    assert out["gaps"] == ["sql", "docker"]
    kinds = [s["kind"] for s in out["next_steps"]]
    assert kinds[:2] == ["learn", "learn"] and "paper" in kinds and "verify" in kinds


def test_an_eligibility_miss_comes_first(make_client, auth, db, rit):
    role = _role(db, rit.company, min_cgpa=9.5)
    rit.student.cgpa = 7.0
    db.commit()
    out = make_client("rit").get(f"/api/portal/me/employers/{rit.company.id}",
                                 headers=auth(rit.student.user), params={"role_id": role.id}).json()
    assert out["eligibility"][0] == {"label": "CGPA 9.5+", "ok": False, "detail": "Yours: 7.0"}
    assert out["next_steps"][0]["kind"] == "eligibility"


def test_a_typed_role_falls_back_to_the_framework(make_client, auth, rit):
    out = make_client("rit").get(f"/api/portal/me/employers/{rit.company.id}", headers=auth(rit.student.user),
                                 params={"job_role": "Data Analyst"}).json()
    assert out["requirements_source"] == "the standard Data Analyst profile"
    r = make_client("rit").get(f"/api/portal/me/employers/{rit.company.id}", headers=auth(rit.student.user))
    assert r.status_code == 422


def test_closed_roles_and_unreviewed_leads_are_not_offered(make_client, auth, db, rit):
    _role(db, rit.company, title="Old role", status="closed")
    live = _role(db, rit.company, title="Live role")
    lead = factories.make_company(db, college=rit.college, name="Pending Lead Ltd")
    lead.review_status = "pending"
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    options = {o["name"]: o for o in c.get("/api/portal/me/employers", headers=h).json()}
    assert "Pending Lead Ltd" not in options
    assert [r["id"] for r in options[rit.company.name]["roles"]] == [live.id]
    assert c.get(f"/api/portal/me/employers/{lead.id}", headers=h, params={"job_role": "X"}).status_code == 404


def test_another_colleges_employer_is_not_found(make_client, auth, db, rit, bmsce):
    role = _role(db, bmsce.company)
    c, h = make_client("rit"), auth(rit.student.user)
    assert c.get(f"/api/portal/me/employers/{bmsce.company.id}", headers=h,
                 params={"role_id": role.id}).status_code == 404
    # Nor can a role id from elsewhere be smuggled in under my company.
    assert c.get(f"/api/portal/me/employers/{rit.company.id}", headers=h,
                 params={"role_id": role.id}).status_code == 404
    r = c.put("/api/portal/me/career", headers=h,
              json={"targets": [{"role": "SE", "company_id": bmsce.company.id}]})
    assert r.status_code == 404


def test_an_employer_target_is_its_own_line(make_client, auth, db, rit):
    role = _role(db, rit.company)
    other = factories.make_company(db, college=rit.college, name="Other Co")
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.put("/api/portal/me/career", headers=h, json={"targets": [
        {"role": "Software Engineer", "company_id": rit.company.id, "role_id": role.id},
        {"role": "Software Engineer", "company_id": other.id},
    ]})
    assert r.status_code == 200, r.text
    targets = r.json()["targets"]
    assert len(targets) == 2
    # With no skills of its own, the target takes the employer's list.
    assert targets[0]["skills"] == ["Python", "SQL", "Docker"] and targets[0]["company"] == rit.company.name
    roles = c.get("/api/portal/me/readiness", headers=h).json()["roles"]
    assert [x["role"] for x in roles] == [f"Software Engineer at {rit.company.name}", "Software Engineer at Other Co"]
    assert roles[0]["requirements_source"] == f"{rit.company.name}'s posting for this role"


def test_a_plan_aimed_at_the_employer_is_told_about_it(make_client, auth, db, rit, monkeypatch):
    role = _role(db, rit.company, min_cgpa=9.9)
    seen = {}

    def plan(student, *, role, readiness, days=30, minutes_per_day=45, context=""):
        seen.update(role=role, context=context)
        return {"title": "t", "summary": "s", "days": [{"day": 1, "focus": "f", "tasks": []}]}

    monkeypatch.setattr(coach_ai, "build_prep_plan", plan)
    r = make_client("rit").post("/api/portal/me/plan", headers=auth(rit.student.user),
                                json={"company_id": rit.company.id, "role_id": role.id})
    assert r.status_code == 201, r.text
    assert seen["role"] == "Software Engineer"
    assert rit.company.name in seen["context"] and "sql" in seen["context"]
    assert "CGPA 9.9+" in seen["context"]
    assert r.json()["extra"]["company"] == rit.company.name
