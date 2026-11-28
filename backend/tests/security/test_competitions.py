"""Competition discovery.

It spends credit and sends students to register somewhere real, so: nothing
scans until the platform owner switches it on, and a week's scheduled scan
runs once; a registration link the model was never shown is dropped; a
re-found competition never undoes the owner's edit or hide; students see open,
published competitions matched to their discipline, and their own marks only.
"""

from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.models.competition import Competition, CompetitionInterest, CompetitionScan
from app.models.platform_setting import get_platform_settings
from app.services import ai_service, competitions
from tests.security.test_independent_students import _verified, outbox  # noqa: F401 - fixture

TODAY = date.today()


def _comp(db, title="Smart Hack", **kw):
    c = Competition(dedupe_key=competitions.dedupe_key(title, kw.get("organiser")), title=title,
                    registration_url=kw.pop("registration_url", "https://unstop.example/smart-hack"),
                    kind=kw.pop("kind", "hackathon"), status=kw.pop("status", "published"),
                    source=kw.pop("source", "admin"),
                    registration_deadline=kw.pop("registration_deadline", TODAY + timedelta(days=10)), **kw)
    db.add(c)
    db.commit()
    return c


ITEM = {"title": "Code Sprint", "organiser": "Acme", "kind": "coding_contest", "mode": "online", "location": None,
        "eligibility": "Any year", "disciplines": ["computer_science"], "skills": ["Python"], "summary": "Solve problems.",
        "prizes": None, "team_size": "1", "fee": "Free", "registration_url": "https://acme.example/sprint",
        "registration_deadline": TODAY + timedelta(days=5), "starts_on": None, "ends_on": None}


# --- What students see ------------------------------------------------------------


def test_students_see_open_published_competitions_for_their_discipline(make_client, auth, db, rit):
    rit.student.programme, rit.student.branch = "B.Tech", "Computer Science"
    db.commit()
    _comp(db, "Open Hack", disciplines=["any"], skills=["Python"])
    _comp(db, "CS Contest", disciplines=["computer_science"])
    _comp(db, "Case Challenge", kind="case_competition", disciplines=["management"])
    _comp(db, "Closed Hack", registration_deadline=TODAY - timedelta(days=1))
    _comp(db, "Hidden Hack", status="hidden")
    c, h = make_client("rit"), auth(rit.student.user)
    for_you = c.get("/api/portal/competitions", headers=h).json()
    assert {i["title"] for i in for_you["items"]} == {"Open Hack", "CS Contest"}
    assert "computer_science" in for_you["disciplines"]
    everything = c.get("/api/portal/competitions", params={"scope": "all"}, headers=h).json()
    assert {i["title"] for i in everything["items"]} == {"Open Hack", "CS Contest", "Case Challenge"}
    assert c.get("/api/portal/competitions", params={"scope": "all", "kind": "case_competition"},
                 headers=h).json()["items"][0]["title"] == "Case Challenge"


def test_skill_matches_come_first(make_client, auth, db, rit):
    from app.models.student_skill import STUDENT
    from app.services import skills
    skills.record(db, rit.student, ["Python"], source=STUDENT)
    db.commit()
    _comp(db, "Plain", disciplines=["any"], registration_deadline=TODAY + timedelta(days=1))
    _comp(db, "Pythonic", disciplines=["any"], skills=["Python"], registration_deadline=TODAY + timedelta(days=20))
    items = make_client("rit").get("/api/portal/competitions", headers=auth(rit.student.user)).json()["items"]
    assert [i["title"] for i in items] == ["Pythonic", "Plain"]
    assert items[0]["your_skills"] == ["Python"]


def test_marks_are_each_students_own(make_client, auth, db, rit, bmsce):
    comp = _comp(db, disciplines=["any"])
    mine, h = make_client("rit"), auth(rit.student.user)
    assert mine.put(f"/api/portal/competitions/{comp.id}/mark", headers=h, json={"status": "registered"}).json() == {"mark": "registered"}
    got = mine.get("/api/portal/competitions", params={"scope": "mine"}, headers=h).json()
    assert got["items"][0]["mark"] == "registered" and got["counts"]["registered"] == 1
    theirs = make_client("bmsce").get("/api/portal/competitions", params={"scope": "mine"}, headers=auth(bmsce.student.user)).json()
    assert theirs["items"] == []
    mine.put(f"/api/portal/competitions/{comp.id}/mark", headers=h, json={"status": None})
    assert db.query(CompetitionInterest).count() == 0
    hidden = _comp(db, "Gone", status="hidden")
    assert mine.put(f"/api/portal/competitions/{hidden.id}/mark", headers=h, json={"status": "saved"}).status_code == 404


def test_a_student_with_no_college_can_browse(make_client, db, outbox):  # noqa: F811
    _comp(db, disciplines=["any"])
    c, h = _verified(make_client, outbox, db)
    assert len(c.get("/api/portal/competitions", headers=h).json()["items"]) == 1


# --- The scan -------------------------------------------------------------------------


def test_an_unseen_registration_link_is_dropped(monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    seen = "https://unstop.example/real-hack"
    reply = SimpleNamespace(stop_reason="end_turn", usage=None, model="claude-sonnet-5-5", content=[
        SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url=seen)]),
        SimpleNamespace(type="text", text=(
            '[{"title": "Real Hack", "registration_url": "%s", "kind": "hackathon", "disciplines": ["Engineering", "astrology"]},'
            ' {"title": "Made Up", "registration_url": "https://unstop.example/made-up"}]' % seen)),
    ])
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))
    client.with_options = lambda **kw: client
    monkeypatch.setattr(ai_service, "_get_client", lambda: client)
    items, meta = ai_service.discover_competitions(today=TODAY)
    assert [i["title"] for i in items] == ["Real Hack"] and meta["dropped"] == 1
    assert items[0]["disciplines"] == ["engineering"]


def test_a_refound_competition_keeps_the_owners_edits(db):
    edited = _comp(db, "Code Sprint", organiser="Acme", source="admin", summary="Owner's words",
                   registration_deadline=TODAY + timedelta(days=2))
    found_new = competitions.store(db, None, [ITEM, {**ITEM, "title": "Brand New", "organiser": "Beta"}])
    db.refresh(edited)
    assert found_new == 1 and edited.summary == "Owner's words"
    assert edited.registration_deadline == TODAY + timedelta(days=2)
    scanned = db.query(Competition).filter_by(title="Brand New").one()
    competitions.store(db, None, [{**ITEM, "title": "Brand New 2026", "organiser": "Beta",
                                   "registration_deadline": TODAY + timedelta(days=30)}])
    db.refresh(scanned)
    assert scanned.registration_deadline == TODAY + timedelta(days=30)  # same contest, fresher date


def test_the_cron_does_nothing_until_switched_on_and_runs_once_a_week(make_client, db, monkeypatch):
    monkeypatch.setattr(settings, "CRON_TOKEN", "secret")
    queued = []
    monkeypatch.setattr(competitions, "execute_claimed_scan", lambda scan_id: queued.append(scan_id))
    # A Wednesday after the scan hour.
    wednesday = datetime.combine(competitions.week_of(TODAY) + timedelta(days=2), datetime.min.time()).replace(hour=9)
    from app.routers import competitions as router
    monkeypatch.setattr(router, "local_now", lambda: wednesday)
    c, h = make_client(), {"X-Cron-Token": "secret"}
    assert c.post("/api/competitions/cron/run", headers=h).json()["scheduled"] is False
    get_platform_settings(db).competition_scan_schedule_enabled = True
    db.commit()
    first = c.post("/api/competitions/cron/run", headers=h).json()
    assert first["queued"] and queued == [first["queued"]]
    assert c.post("/api/competitions/cron/run", headers=h).json()["queued"] is None
    assert c.post("/api/competitions/cron/run", headers={"X-Cron-Token": "wrong"}).status_code == 404


def test_the_console_is_the_owners(make_client, auth, db, rit, platform_admin, monkeypatch):
    console = make_client("admin")
    for who in (rit.head, rit.student.user):
        assert console.get("/api/competitions/platform", headers=auth(who)).status_code in (401, 403)
        assert console.post("/api/competitions/scan", headers=auth(who)).status_code in (401, 403)
    h = auth(platform_admin)
    bad = console.post("/api/competitions", headers=h, json={"title": "X Hack", "registration_url": "unstop.example/x"})
    assert bad.status_code == 422
    made = console.post("/api/competitions", headers=h, json={
        "title": "X Hack", "organiser": "X", "registration_url": "https://x.example/register",
        "disciplines": ["engineering"], "kind": "hackathon", "registration_deadline": (TODAY + timedelta(days=3)).isoformat()})
    assert made.status_code == 201 and made.json()["status"] == "published"
    assert console.post("/api/competitions", headers=h, json={"title": "X Hack 2026", "organiser": "X",
                                                              "registration_url": "https://x.example/r"}).status_code == 409
    hid = console.put(f"/api/competitions/{made.json()['id']}", headers=h, json={"status": "hidden"}).json()
    assert hid["status"] == "hidden"
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(competitions, "execute_claimed_scan", lambda scan_id: None)
    assert console.post("/api/competitions/scan", headers=h).status_code == 202
    assert console.post("/api/competitions/scan", headers=h).status_code == 409


def test_old_listings_are_pruned(db):
    _comp(db, "Ancient", registration_deadline=TODAY - timedelta(days=400))
    _comp(db, "Recent", registration_deadline=TODAY - timedelta(days=10))
    assert competitions.prune(db) == 1
    assert [c.title for c in db.query(Competition)] == ["Recent"]


@pytest.mark.parametrize("programme,branch,expected", [
    ("B.Tech", "Computer Science", {"engineering", "computer_science"}),
    ("MBA", "Marketing", {"management"}),
    (None, "Mechanical", {"engineering"}),
    ("B.Com", "", {"commerce"}),
])
def test_disciplines(programme, branch, expected):
    got = competitions.disciplines_of(SimpleNamespace(programme=programme, branch=branch))
    assert expected <= got


def test_scan_rows_only_from_claims(db):
    assert competitions.claim_scan(db) is not None
    assert competitions.claim_scan(db) is None
    assert db.query(CompetitionScan).count() == 1
