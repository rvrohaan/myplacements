"""Competitive exam pathways.

The catalogue appears by itself and never overwrites the owner's edits or
brings back what was deleted by hand; exams for the student's discipline come
first; marks are each student's own; and the AI cycle check keeps dates only
with an official page it was actually shown behind them.
"""

from datetime import date
from types import SimpleNamespace

from app.core.config import settings
from app.models.exam_pathway import ExamFollow, ExamPathway
from app.services import ai_service
from app.services import exam_pathways as exams
from tests.security.test_independent_students import _verified, outbox  # noqa: F401 - fixture

URL = "/api/portal/exams"


def test_the_catalogue_appears_and_keeps_the_owners_edits(db):
    assert exams.ensure_catalogue(db) == len(exams.CATALOGUE)
    gate = db.query(ExamPathway).filter_by(slug="gate").one()
    gate.usual_timing = "Owner's wording"
    db.commit()
    assert exams.ensure_catalogue(db) == 0
    db.refresh(gate)
    assert gate.usual_timing == "Owner's wording"
    assert all(r["url"].startswith("https://") for c in exams.CATALOGUE for r in c["resources"])
    assert all((c["official_url"] or "https://").startswith("https://") for c in exams.CATALOGUE)


def test_the_students_discipline_comes_first(make_client, auth, db, rit):
    rit.student.programme, rit.student.branch = "B.Tech", "Mechanical"
    db.commit()
    got = make_client("rit").get(URL, headers=auth(rit.student.user)).json()
    first = got["items"][0]
    assert first["specific"] and "engineering" in first["disciplines"]
    by_slug = {i["slug"]: i for i in got["items"]}
    assert by_slug["cat"]["relevant"] and not by_slug["cat"]["specific"]
    assert not by_slug["csir-net"]["relevant"]
    assert by_slug["gate"]["cycle"] is None and "check the official site" in by_slug["gate"]["check_note"]


def test_following_is_each_students_own_and_hidden_exams_go(make_client, auth, db, rit, bmsce):
    c, h = make_client("rit"), auth(rit.student.user)
    items = c.get(URL, headers=h).json()["items"]
    cat = next(i for i in items if i["slug"] == "cat")
    assert c.put(f"{URL}/{cat['id']}/follow", headers=h, json={"following": True}).json() == {"following": True}
    mine = c.get(URL, headers=h).json()["items"]
    assert mine[0]["slug"] == "cat" and mine[0]["following"]
    theirs = make_client("bmsce").get(URL, headers=auth(bmsce.student.user)).json()["items"]
    assert not any(i["following"] for i in theirs)
    row = db.get(ExamPathway, cat["id"])
    row.status = "hidden"
    db.commit()
    assert "cat" not in {i["slug"] for i in c.get(URL, headers=h).json()["items"]}
    assert c.put(f"{URL}/{cat['id']}/follow", headers=h, json={"following": False}).status_code == 404
    assert db.query(ExamFollow).count() == 1


def test_a_student_with_no_college_sees_it(make_client, db, outbox):  # noqa: F811
    c, h = _verified(make_client, outbox, db)
    assert len(c.get(URL, headers=h).json()["items"]) == len(exams.CATALOGUE)


def test_the_console_is_the_owners(make_client, auth, db, rit, platform_admin):
    console = make_client("admin")
    assert console.get("/api/exam-pathways", headers=auth(rit.head)).status_code in (401, 403)
    h = auth(platform_admin)
    items = console.get("/api/exam-pathways", headers=h).json()["items"]
    gate = next(i for i in items if i["slug"] == "gate")
    r = console.put(f"/api/exam-pathways/{gate['id']}", headers=h, json={
        "cycle_label": "GATE 2027", "cycle_dates": "February 2027", "cycle_url": "https://gate.example.ac.in/",
        "official_url": "https://gate.example.ac.in/", "cycle_checked_on": "2026-11-22",
        "resources": [{"label": "NPTEL", "url": "https://nptel.ac.in"}, {"label": "Bad", "url": "nptel.ac.in"}]})
    assert r.status_code == 200 and [x["label"] for x in r.json()["resources"]] == ["NPTEL"]
    assert console.put(f"/api/exam-pathways/{gate['id']}", headers=h, json={"official_url": "gate.ac.in"}).status_code == 422
    seen = make_client("rit").get(URL, headers=auth(rit.student.user)).json()["items"]
    assert next(i for i in seen if i["slug"] == "gate")["cycle"]["label"] == "GATE 2027"
    assert console.delete(f"/api/exam-pathways/{gate['id']}", headers=h).status_code == 409
    made = console.post("/api/exam-pathways", headers=h, json={"name": "XAT", "category": "postgraduate",
                                                              "official_url": "https://xatonline.example"})
    assert made.status_code == 201 and made.json()["slug"] == "xat"
    assert console.delete(f"/api/exam-pathways/{made.json()['id']}", headers=h).status_code == 204


def test_the_cycle_check_keeps_dates_only_with_a_page_it_was_shown(monkeypatch):
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")

    def run(source):
        reply = SimpleNamespace(stop_reason="end_turn", usage=None, model="claude-sonnet-5-5", content=[
            SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url="https://iimcat.ac.in/notice")]),
            SimpleNamespace(type="text", text=(
                '{"cycle_label": "CAT 2026", "exam_dates": "29 November 2026", "registration": "August-September",'
                ' "source_url": "%s", "official_url": "https://iimcat.ac.in"}' % source)),
        ])
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: reply))
        client.with_options = lambda **kw: client
        monkeypatch.setattr(ai_service, "_get_client", lambda: client)
        return ai_service.check_exam_cycle(name="CAT", full_name=None, conducting_body="IIMs",
                                           official_url="https://iimcat.ac.in", today=date(2026, 11, 22))

    fields, _ = run("https://iimcat.ac.in/bulletin")
    assert fields["cycle_dates"] == "29 November 2026" and fields["cycle_url"] == "https://iimcat.ac.in/bulletin"
    fields, meta = run("https://cat-coaching.example/dates")
    assert fields["cycle_dates"] is None and fields["cycle_url"] is None
    assert "https://cat-coaching.example/dates" in meta["dropped"]
