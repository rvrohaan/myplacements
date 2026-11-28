"""The national company directory.

It shows every student facts about real employers, drawn partly from what
colleges recorded, so: only public fields ever leave a college's row; nothing
reaches a student until the platform owner publishes it; a re-import never
overwrites what the owner curated; whether a student's college works with the
employer is said only to that college's students; and an AI draft keeps only
links the model was actually shown.
"""

from datetime import datetime
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.models.company_directory import CompanyProfile
from app.models.job_lead import JobPosting
from app.services import ai_service
from app.services import company_directory as directory
from tests import factories
from tests.security.test_independent_students import _verified, outbox  # noqa: F401 - fixture


def _profile(db, name="Acme", status="published", **kw):
    p = CompanyProfile(company_key=directory.company_key(name), name=name, status=status, **kw)
    db.add(p)
    db.commit()
    return p


# --- Drafting from the colleges ---------------------------------------------------


def test_import_merges_colleges_and_copies_only_public_fields(db, rit, bmsce):
    factories.make_company(db, college=rit.college, name="Infosys Ltd", sector="IT Services",
                           careers_url="https://careers.infosys.example", notes="Our MoU is shaky",
                           salary_min=3.6, products_services="Finacle")
    factories.make_company(db, college=bmsce.college, name="infosys", sector="IT Services")
    declined = factories.make_company(db, college=rit.college, name="Shady Lead")
    declined.review_status = "declined"
    db.commit()

    out = directory.import_from_colleges(db)
    p = db.query(CompanyProfile).filter_by(company_key="infosys").one()
    assert p.status == "draft" and p.source == "colleges"
    assert p.sector == "IT Services" and p.careers_url == "https://careers.infosys.example"
    assert p.products_services == "Finacle"
    assert "MoU" not in str(directory.to_admin(p))
    assert not db.query(CompanyProfile).filter_by(company_key="shady lead").first()
    assert out["created"] >= 1


def test_reimport_fills_gaps_but_never_overwrites_or_unhides(db, rit):
    factories.make_company(db, college=rit.college, name="Wipro", sector="IT Services",
                           website="https://wipro.example")
    curated = _profile(db, name="Wipro", sector="Technology & Consulting", status="published")
    hidden = _profile(db, name=rit.company.name, status="hidden")
    directory.import_from_colleges(db)
    db.refresh(curated)
    db.refresh(hidden)
    assert curated.sector == "Technology & Consulting" and curated.website == "https://wipro.example"
    assert curated.status == "published" and hidden.status == "hidden"


# --- What students see ------------------------------------------------------------


def test_students_see_published_profiles_only(make_client, auth, db, rit):
    pub = _profile(db, name="Zoho", sector="Software Products", locations="Chennai")
    draft = _profile(db, name="Draft Co", status="draft")
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.get("/api/portal/directory", headers=h).json()
    assert [i["name"] for i in r["items"]] == ["Zoho"] and r["sectors"] == [{"sector": "Software Products", "count": 1}]
    assert c.get("/api/portal/directory", params={"location": "chennai"}, headers=h).json()["total"] == 1
    assert c.get("/api/portal/directory", params={"q": "nothing"}, headers=h).json()["total"] == 0
    assert c.get(f"/api/portal/directory/{pub.id}", headers=h).status_code == 200
    assert c.get(f"/api/portal/directory/{draft.id}", headers=h).status_code == 404
    assert c.get("/api/portal/directory", headers=auth(rit.head)).status_code == 403


def test_a_student_with_no_college_can_browse(make_client, db, outbox):  # noqa: F811
    p = _profile(db, name="Zoho")
    c, h = _verified(make_client, outbox, db)
    assert c.get("/api/portal/directory", headers=h).json()["total"] == 1
    assert c.get(f"/api/portal/directory/{p.id}", headers=h).json()["on_campus"] is None


def test_on_campus_is_told_only_to_that_colleges_students(make_client, auth, db, rit, bmsce):
    p = _profile(db, name=rit.company.name)
    mine = make_client("rit").get(f"/api/portal/directory/{p.id}", headers=auth(rit.student.user)).json()
    assert mine["on_campus"]["company_id"] == rit.company.id
    theirs = make_client("bmsce").get(f"/api/portal/directory/{p.id}", headers=auth(bmsce.student.user)).json()
    assert theirs["on_campus"] is None


def test_verified_openings_match_under_the_employers_usual_names(make_client, auth, db, rit):
    p = _profile(db, name="Tata Consultancy Services")
    now = datetime.utcnow()
    db.add_all([
        JobPosting(company_name="TCS", role_title="Ninja", lead_type="job", verified=True,
                   dedupe_key="tcs|ninja", discovered_at=now, source_url="https://tcs.example/1"),
        JobPosting(company_name="TCS Ltd", role_title="Made up", lead_type="job", verified=False,
                   dedupe_key="tcs|madeup", discovered_at=now),
        JobPosting(company_name="Infosys", role_title="SE", lead_type="job", verified=True,
                   dedupe_key="infosys|se", discovered_at=now),
    ])
    db.commit()
    r = make_client("rit").get(f"/api/portal/directory/{p.id}", headers=auth(rit.student.user)).json()
    assert [o["role_title"] for o in r["openings"]] == ["Ninja"]


# --- Curation ---------------------------------------------------------------------


def test_curation_is_the_platform_owners(make_client, auth, db, rit, platform_admin):
    console = make_client("admin")
    for who in (rit.head, rit.student.user):
        assert console.get("/api/company-directory", headers=auth(who)).status_code in (401, 403)
        assert console.post("/api/company-directory/import", headers=auth(who)).status_code in (401, 403)
    h = auth(platform_admin)
    r = console.post("/api/company-directory", headers=h, json={"name": "Freshworks", "sector": "SaaS"})
    assert r.status_code == 201 and r.json()["status"] == "draft"
    assert console.post("/api/company-directory", headers=h, json={"name": "Freshworks Pvt Ltd"}).status_code == 409
    assert console.put(f"/api/company-directory/{r.json()['id']}", headers=h,
                       json={"careers_url": "careers.freshworks.com"}).status_code == 422
    pid = r.json()["id"]
    assert console.post("/api/company-directory/status", headers=h,
                        json={"ids": [pid], "status": "published"}).json() == {"updated": 1}
    listing = console.get("/api/company-directory", headers=h).json()
    assert listing["counts"]["published"] == 1


def test_an_ai_draft_keeps_only_links_it_was_shown(monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    reply = SimpleNamespace(stop_reason="end_turn", usage=None, model="claude-sonnet-5-5", content=[
        SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url="https://www.acme.example/about")]),
        SimpleNamespace(type="text", text=(
            '{"name": "Acme", "sector": "Software", "website": "https://acme.example",'
            ' "careers_url": "https://jobs.acme-invented.example", "engineering_blog_url": "not a url"}')),
    ])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))
    client.with_options = lambda **kw: client
    monkeypatch.setattr(ai_service, "_get_client", lambda: client)
    fields, meta = ai_service.describe_company(company="Acme")
    assert fields["website"] == "https://acme.example" and fields["sector"] == "Software"
    assert fields["careers_url"] is None and fields["engineering_blog_url"] is None
    assert meta["dropped"] == ["https://jobs.acme-invented.example"]


def test_an_ai_draft_is_not_saved_into_the_profile(make_client, auth, db, platform_admin, monkeypatch):
    p = _profile(db, name="Acme", status="draft")
    monkeypatch.setattr(ai_service, "describe_company",
                        lambda **kw: ({"sector": "Software"}, {"sources": ["https://acme.example"]}))
    r = make_client("admin").post(f"/api/company-directory/{p.id}/draft", headers=auth(platform_admin))
    assert r.status_code == 200 and r.json()["fields"]["sector"] == "Software"
    db.refresh(p)
    assert p.sector is None and p.sources == ["https://acme.example"]


@pytest.mark.parametrize("bad", ["", "   "])
def test_a_profile_needs_a_name(make_client, auth, platform_admin, bad):
    r = make_client("admin").post("/api/company-directory", headers=auth(platform_admin), json={"name": bad})
    assert r.status_code == 422


# --- The plan allowance -----------------------------------------------------------


def test_free_opens_five_companies_a_month_and_reopening_is_free(make_client, auth, db, rit):
    profiles = [_profile(db, name=f"Co {i}", careers_url=f"https://co{i}.example/careers", about="Secret sauce")
                for i in range(7)]
    c, h = make_client("rit"), auth(rit.student.user)
    for p in profiles[:5]:
        r = c.get(f"/api/portal/directory/{p.id}", headers=h).json()
        assert r["locked"] is False and r["careers_url"]
    again = c.get(f"/api/portal/directory/{profiles[0].id}", headers=h).json()
    assert again["locked"] is False and again["access"]["used"] == 5

    locked = c.get(f"/api/portal/directory/{profiles[5].id}", headers=h).json()
    assert locked["locked"] is True and "5 on the Free plan" in locked["message"] and "Premium" in locked["message"]
    for leaked in ("careers_url", "website", "openings", "developments", "products_services", "tech_stack"):
        assert leaked not in locked
    listing = c.get("/api/portal/directory", headers=h).json()
    assert listing["access"] == {**listing["access"], "used": 5, "limit": 5}
    assert sorted(listing["opened"]) == sorted(p.id for p in profiles[:5])
    assert all("careers_url" not in i for i in listing["items"])


def test_a_paid_plan_opens_more(make_client, auth, db, rit, gold):
    profiles = [_profile(db, name=f"Co {i}") for i in range(6)]
    c, h = make_client("rit"), auth(rit.student.user)
    assert all(c.get(f"/api/portal/directory/{p.id}", headers=h).json()["locked"] is False for p in profiles)
    assert c.get("/api/portal/directory", headers=h).json()["access"]["limit"] == 200


def test_the_allowance_resets_each_month(db, rit):
    from datetime import date

    profiles = [_profile(db, name=f"Co {i}") for i in range(6)]
    october = date(2026, 10, 15)
    for p in profiles[:5]:
        directory.open_profile(db, p, rit.student, today=october)
    assert directory.open_profile(db, profiles[5], rit.student, today=october)["locked"] is True
    assert directory.open_profile(db, profiles[5], rit.student, today=date(2026, 11, 1))["locked"] is False


def test_company_opens_are_not_counted_like_ai_calls(db, rit):
    from app.services import entitlements

    with pytest.raises(ValueError):
        entitlements.count(db, rit.student, "company_profile")
    keys = [f["key"] for f in entitlements.summary(db, rit.student)["features"]]
    assert "company_profile" in keys


# --- Official recruitment channels --------------------------------------------------


def test_an_official_email_must_be_on_the_companys_own_domain():
    good, problems = directory.clean_channels([
        {"kind": "email", "email": "Freshers@careers.Infosys.com"},
        {"kind": "email", "email": "infosys.hr@gmail.com"},
        {"kind": "email", "email": "jobs@infosys-careers.example"},
        {"kind": "job_portal", "url": "careers.infosys.com"},
        {"kind": "campus_programme", "url": "https://www.infosys.com/careers/graduates"},
        {"kind": "campus_programme", "url": "https://www.infosys.com/careers/graduates/"},
        {"kind": "made_up", "url": "https://x.example"},
    ], "https://www.infosys.com")
    assert [(c["kind"], c.get("email") or c.get("url")) for c in good] == [
        ("campus_programme", "https://www.infosys.com/careers/graduates"),
        ("email", "freshers@careers.infosys.com")]
    assert len(problems) == 4 and any("free mail" in p for p in problems)
    _, no_site = directory.clean_channels([{"kind": "email", "email": "jobs@acme.example"}], None)
    assert "add its website first" in no_site[0]


def test_owner_saves_channels_and_students_see_them(make_client, auth, db, rit, platform_admin):
    p = _profile(db, name="Infosys", website="https://www.infosys.com")
    console, h = make_client("admin"), auth(platform_admin)
    bad = console.put(f"/api/company-directory/{p.id}", headers=h,
                      json={"recruitment_channels": [{"kind": "email", "email": "infy.jobs@gmail.com"}]})
    assert bad.status_code == 422 and "free mail" in bad.json()["detail"]
    channels = [{"kind": "campus_programme", "label": "InfyTQ", "url": "https://www.infosys.com/infytq"},
                {"kind": "fraud_notice", "url": "https://www.infosys.com/careers/fraud-alert"}]
    assert console.put(f"/api/company-directory/{p.id}", headers=h,
                       json={"recruitment_channels": channels}).status_code == 200
    seen = make_client("rit").get(f"/api/portal/directory/{p.id}", headers=auth(rit.student.user)).json()
    assert [c["label"] for c in seen["recruitment_channels"]] == ["InfyTQ", "Fraud warning from the company"]
    assert seen["official_domain"] == "infosys.com"


def test_a_locked_profile_lists_no_channels(db, rit):
    profiles = [_profile(db, name=f"Co {i}", website=f"https://co{i}.example",
                         recruitment_channels=[{"kind": "job_portal", "label": "Portal", "url": f"https://co{i}.example/apply"}])
                for i in range(6)]
    for p in profiles[:5]:
        assert directory.open_profile(db, p, rit.student)["recruitment_channels"]
    locked = directory.open_profile(db, profiles[5], rit.student)
    assert locked["locked"] and "recruitment_channels" not in locked and "official_domain" not in locked


def test_ai_channels_keep_only_opened_links_and_own_domain_emails(make_client, auth, db, platform_admin, monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    reply = SimpleNamespace(stop_reason="end_turn", usage=None, model="claude-sonnet-5-5", content=[
        SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url="https://www.acme.example/careers")]),
        SimpleNamespace(type="text", text=(
            '{"name": "Acme", "website": "https://www.acme.example", "recruitment_channels": ['
            '{"kind": "campus_programme", "label": "Acme Grad", "url": "https://www.acme.example/grad"},'
            '{"kind": "job_portal", "label": "Portal", "url": "https://apply.invented.example"},'
            '{"kind": "email", "email": "campus@acme.example"},'
            '{"kind": "email", "email": "acme.hiring@gmail.com"}]}')),
    ])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))
    client.with_options = lambda **kw: client
    monkeypatch.setattr(ai_service, "_get_client", lambda: client)
    p = _profile(db, name="Acme", status="draft")
    r = make_client("admin").post(f"/api/company-directory/{p.id}/draft", headers=auth(platform_admin)).json()
    got = [(c["kind"], c.get("url") or c.get("email")) for c in r["fields"]["recruitment_channels"]]
    assert got == [("campus_programme", "https://www.acme.example/grad"), ("email", "campus@acme.example")]
    assert "https://apply.invented.example" in r["dropped_links"]
