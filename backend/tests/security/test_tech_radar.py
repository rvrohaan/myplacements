"""TechRadar.

It spends real credit and puts claims about real companies in front of
students, so: nothing runs until the platform owner switches it on; a week's
scheduled run happens once however often the cron ticks; only companies the
colleges actually have are read, each company once however many colleges have
it; a link the model was never shown is dropped, not flagged; and students see
only their own college's companies (or a name they typed), never hidden items.
"""

import itertools
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.models.company import CompanyRole
from app.models.platform_setting import get_platform_settings
from app.models.tech_radar import TechDevelopment, TechRadarCompany, TechRadarScan
from app.services import ai_service, tech_radar
from app.routers import tech_radar as radar_router
from tests import factories

ITEM = {"title": "How we rebuilt search", "source_url": "https://eng.acme.com/search",
        "source_name": "Acme Engineering", "source_type": "engineering_blog", "published_on": date(2026, 10, 1),
        "summary": "Moved search to vectors.", "concepts": ["vector search"], "skills": ["Python", "Elasticsearch"],
        "maturity": "production", "suggested_project": "Build a small semantic search."}


_n = itertools.count(1)


@pytest.fixture
def fake_ai(monkeypatch):
    calls = []

    def discover(*, company, **kw):
        calls.append(company)
        if company == "Broken Co":
            raise ai_service.ScanUnavailable("timeout")
        return [{**ITEM, "source_url": f"https://eng.{company.lower().replace(' ', '')}.com/search"}], {}

    monkeypatch.setattr(ai_service, "discover_tech_developments", discover)
    return calls


def _dev(db, name="Acme", **kw):
    d = TechDevelopment(company_key=tech_radar.company_key(name), company_name=name,
                        dedupe_key=f"{name}|{next(_n)}",
                        title=kw.pop("title", "Rebuilt search"), source_url=kw.pop("source_url", "https://x.test/a"),
                        retrieved_at=kw.pop("retrieved_at", datetime.utcnow()), **kw)
    db.add(d)
    db.commit()
    return d


# --- Which companies --------------------------------------------------------------


def test_follows_each_company_once_however_many_colleges_have_it(db, rit, bmsce):
    factories.make_company(db, college=rit.college, name="Infosys Ltd")
    factories.make_company(db, college=bmsce.college, name="infosys ltd.")
    declined = factories.make_company(db, college=rit.college, name="Shady Lead")
    declined.review_status = "declined"
    db.commit()
    names = {e["key"]: e for e in tech_radar.followed(db)}
    assert names["infosys"]["colleges"] == 2 and len(names["infosys"]["company_ids"]) == 2
    assert "shady lead" not in names


def test_most_pull_first_and_recent_reads_wait(db, rit):
    busy = factories.make_company(db, college=rit.college, name="Busy Co")
    db.add_all([CompanyRole(company_id=busy.id, title=f"Role {i}", status="open") for i in range(3)])
    factories.make_company(db, college=rit.college, name="Quiet Co")
    db.add(TechRadarCompany(company_key=tech_radar.company_key("RIT Corp"), company_name="RIT Corp", last_scanned_at=datetime.utcnow()))
    db.commit()
    picked = [c["name"] for c in tech_radar.pick(db)]
    assert picked[0] == "Busy Co" and "RIT Corp" not in picked and "Quiet Co" in picked


# --- Running ----------------------------------------------------------------------


def test_a_scan_stores_once_and_one_failure_does_not_stop_the_rest(db, rit, fake_ai):
    factories.make_company(db, college=rit.college, name="Broken Co")
    scan = tech_radar.claim_scan(db, triggered_by_id=rit.head.id)
    tech_radar.execute_scan(db, scan)
    assert "Broken Co" in fake_ai and scan.status == "ok"
    assert scan.new_count == scan.companies >= 1 and "Broken Co: timeout" in scan.error
    first = db.query(TechDevelopment).count()

    db.query(TechRadarCompany).update({TechRadarCompany.last_scanned_at: datetime.utcnow() - timedelta(days=60)})
    db.commit()
    again = tech_radar.claim_scan(db, triggered_by_id=rit.head.id)
    tech_radar.execute_scan(db, again)
    assert again.new_count == 0 and db.query(TechDevelopment).count() == first


def test_the_weekly_run_is_a_lock(db):
    week = tech_radar.week_of(date(2026, 11, 18))
    assert week == date(2026, 11, 16)
    assert tech_radar.claim_scan(db, week=week) is not None
    assert tech_radar.claim_scan(db, week=week) is None


def test_the_cron_does_nothing_until_switched_on(make_client, db, rit, monkeypatch):
    queued = []
    monkeypatch.setattr(settings, "CRON_TOKEN", "secret")
    monkeypatch.setattr(tech_radar, "execute_claimed_scan", queued.append)
    monday = datetime(2026, 11, 16, 9, 0)
    monkeypatch.setattr(radar_router, "local_now", lambda: monday)
    c, h = make_client(), {"X-Cron-Token": "secret"}

    assert c.post("/api/tech-radar/cron/run", headers=h).json()["queued"] is None
    get_platform_settings(db).tech_radar_schedule_enabled = True
    db.commit()
    first = c.post("/api/tech-radar/cron/run", headers=h).json()
    assert first["queued"] and queued == [first["queued"]]
    assert c.post("/api/tech-radar/cron/run", headers=h).json()["queued"] is None  # the hour after
    assert db.query(TechRadarScan).count() == 1


def test_scan_now_and_the_switch_are_the_owners(make_client, auth, db, rit, platform_admin, monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(tech_radar, "execute_claimed_scan", lambda _id: None)
    console = make_client("admin")
    assert console.post("/api/tech-radar/scan", headers=auth(rit.head)).status_code in (401, 403)
    assert console.put("/api/tech-radar/platform", headers=auth(rit.head), json={"schedule_enabled": True}).status_code in (401, 403)
    assert console.post("/api/tech-radar/scan", headers=auth(platform_admin)).status_code == 202
    assert console.post("/api/tech-radar/scan", headers=auth(platform_admin)).status_code == 409  # one at a time
    r = console.put("/api/tech-radar/platform", headers=auth(platform_admin), json={"schedule_enabled": True})
    assert r.status_code == 200 and r.json()["schedule_enabled"] is True


# --- The hallucination guard ----------------------------------------------------------


def test_an_unseen_link_is_dropped(monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    seen = "https://eng.acme.com/real"
    reply = SimpleNamespace(stop_reason="end_turn", usage=None, model="claude-sonnet-5-5", content=[
        SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url=seen)]),
        SimpleNamespace(type="text", text=(
            '[{"title": "Real", "source_url": "%s", "skills": ["Go"]},'
            ' {"title": "Invented", "source_url": "https://eng.acme.com/made-up"}]' % seen)),
    ])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))
    client.with_options = lambda **kw: client
    monkeypatch.setattr(ai_service, "_get_client", lambda: client)
    items, meta = ai_service.discover_tech_developments(company="Acme", since=date(2026, 5, 1))
    assert [i["title"] for i in items] == ["Real"] and meta["dropped"] == 1


# --- Reading ----------------------------------------------------------------------


def test_students_see_their_own_colleges_companies_only(make_client, auth, db, rit, bmsce):
    _dev(db, name=rit.company.name)
    _dev(db, name=rit.company.name, title="Retracted", hidden=True)
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.get("/api/portal/me/tech-radar", headers=h, params={"company_id": rit.company.id})
    assert r.status_code == 200 and [d["title"] for d in r.json()["developments"]] == ["Rebuilt search"]
    assert c.get("/api/portal/me/tech-radar", headers=h, params={"company_id": bmsce.company.id}).status_code == 404
    typed = c.get("/api/portal/me/tech-radar", headers=h, params={"company_name": rit.company.name.upper()})
    assert len(typed.json()["developments"]) == 1


def test_news_reaches_the_students_aiming_at_the_company(make_client, auth, db, rit):
    rit.student.career_targets = [{"role": "Analyst", "skills": [], "company_id": rit.company.id}]
    db.commit()
    _dev(db, name=rit.company.name, title="New platform")
    _dev(db, name=rit.company.name, title="Old news", retrieved_at=datetime.utcnow() - timedelta(days=60))
    _dev(db, name="Someone Else", title="Not theirs")
    today = make_client("rit").get("/api/portal/me/today", headers=auth(rit.student.user)).json()
    assert [n["title"] for n in today["tech_news"]] == ["New platform"]


def test_staff_read_it_for_companies_they_can_see(make_client, auth, db, rit, bmsce):
    _dev(db, name=rit.company.name)
    c = make_client("rit")
    r = c.get(f"/api/tech-radar/companies/{rit.company.id}", headers=auth(rit.head))
    assert r.status_code == 200 and len(r.json()["developments"]) == 1
    assert c.get(f"/api/tech-radar/companies/{bmsce.company.id}", headers=auth(rit.head)).status_code == 404
    assert c.get(f"/api/tech-radar/companies/{rit.company.id}", headers=auth(rit.student.user)).status_code == 403


def test_the_owner_can_hide_a_wrong_item(make_client, auth, db, rit, platform_admin):
    d = _dev(db, name=rit.company.name)
    r = make_client("admin").patch(f"/api/tech-radar/developments/{d.id}", headers=auth(platform_admin),
                                   json={"hidden": True})
    assert r.status_code == 200
    assert tech_radar.for_company(db, rit.company.name) == []


# --- Lessons from the first real run ------------------------------------------------


def test_one_employer_under_its_usual_names_is_read_once(db, rit, bmsce):
    factories.make_company(db, college=rit.college, name="TCS")
    factories.make_company(db, college=bmsce.college, name="Tata Consultancy Services Ltd.")
    factories.make_company(db, college=rit.college, name="Zoho Corporation Pvt Ltd")
    factories.make_company(db, college=bmsce.college, name="Zoho")
    keys = [e["key"] for e in tech_radar.followed(db)]
    assert keys.count("tata consultancy services") == 1 and keys.count("zoho") == 1


def test_tracking_parameters_do_not_make_a_second_copy(db, rit):
    company = {"key": "acme", "name": "Acme"}
    tech_radar.store(db, None, company, [{**ITEM, "source_url": "https://eng.acme.com/post?gi=abc123"}])
    tech_radar.store(db, None, company, [{**ITEM, "source_url": "https://eng.acme.com/post?utm_source=x"}])
    rows = db.query(TechDevelopment).filter_by(company_key="acme").all()
    assert [r.source_url for r in rows] == ["https://eng.acme.com/post"]


def test_a_billing_error_stops_the_run_at_once(db, rit, monkeypatch):
    calls = []

    def broke(*, company, **kw):
        calls.append(company)
        raise ai_service.ScanUnavailable("Anthropic API error: Your credit balance is too low")

    monkeypatch.setattr(ai_service, "discover_tech_developments", broke)
    for i in range(3):
        factories.make_company(db, college=rit.college, name=f"Company {i}")
    scan = tech_radar.claim_scan(db, triggered_by_id=rit.head.id)
    tech_radar.execute_scan(db, scan)
    assert len(calls) == 1 and scan.status == "failed"
    # Nothing was read, so every company is still due next time.
    assert all(r.last_scanned_at is None for r in db.query(TechRadarCompany))


# --- The student's news page --------------------------------------------------------


def test_the_news_page_scopes_filters_and_marks_skills(make_client, auth, db, rit, bmsce):
    from app.models.student_skill import StudentSkill
    s = rit.student
    s.career_targets = [{"company": "Zeta Labs", "role": "SDE"}]
    db.add(StudentSkill(student_id=s.id, skill="python", label="Python", source="student"))
    db.commit()
    _dev(db, "Zeta Labs", title="Vector search", skills=["Python", "Rust"])
    _dev(db, rit.company.name, title="New payments stack", skills=["Go"])
    _dev(db, "Faraway Inc", title="Elsewhere", skills=["Go"])
    _dev(db, "Faraway Inc", title="Wrong", hidden=True)
    _dev(db, "Faraway Inc", title="Too old", retrieved_at=datetime.utcnow() - timedelta(days=400))
    c, h = make_client("rit"), auth(s.user)
    url = "/api/portal/tech-news"

    r = c.get(url, headers=h).json()
    assert r["scope"] == "targets" and r["counts"] == {"targets": 1, "college": 1, "all": 3}
    [item] = r["items"]
    assert item["title"] == "Vector search" and item["you_know"] == ["Python"] and item["to_learn"] == ["Rust"]
    assert item["yours"] is True
    assert [i["title"] for i in c.get(url, headers=h, params={"scope": "college"}).json()["items"]] == ["New payments stack"]
    every = c.get(url, headers=h, params={"scope": "all", "skill": "go"}).json()
    assert {i["title"] for i in every["items"]} == {"New payments stack", "Elsewhere"}
    assert {x["name"] for x in every["skills"]} == {"Python", "Rust", "Go"}
    assert c.get(url, headers=h, params={"scope": "all", "company": "faraway"}).json()["total"] == 1

    # Another college's student doesn't get this one's college scope.
    other = make_client("bmsce").get(url, headers=auth(bmsce.student.user)).json()
    assert other["counts"]["college"] == 0 and other["counts"]["targets"] == 0 and other["scope"] == "all"
