"""The AI usage ledger.

The ledger is only worth having if every call lands in it with the right
college and person, at a defensible cost, without ever breaking the request it
is recording - and if only the platform owner can read it back.
"""

import json
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.models.ai_usage import AIUsage
from app.services import ai_usage, coach_ai


def _message(model="claude-opus-5-5", *, input_tokens=1000, output_tokens=500, cache_read=0,
             searches=0, text="[]"):
    return SimpleNamespace(
        model=model, stop_reason="end_turn", _request_id="req_test",
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens,
                              cache_read_input_tokens=cache_read, cache_creation_input_tokens=0,
                              server_tool_use=SimpleNamespace(web_search_requests=searches)),
    )


@pytest.fixture
def fake_claude(monkeypatch):
    """The coach's streaming client, replaced by one that hands back a message
    with known usage - so the whole request path runs, minus the network."""
    sent = {}

    class Stream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return sent["message"]

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(stream=lambda **kw: Stream())))
    monkeypatch.setattr(coach_ai, "_get_client", lambda: client)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "test-key")
    return sent


def test_cost_follows_the_list_price():
    # Opus 5.5: $4 in / $20 out per million.
    assert ai_usage.cost_usd("claude-opus-5-5", input_tokens=1_000_000, output_tokens=1_000_000) == 24.0
    # Cache reads at a tenth of input, web searches at a cent each.
    assert ai_usage.cost_usd("claude-sonnet-5", cache_read_tokens=1_000_000) == 0.2
    assert ai_usage.cost_usd("claude-opus-5", web_searches=12) == 0.12
    # An unknown model is costed at the dearest known rate, never as free.
    assert ai_usage.cost_usd("claude-something-new", input_tokens=1_000_000) == 5.0


def test_a_portal_call_is_recorded_against_the_student_and_college(make_client, auth, db, rit, fake_claude):
    fake_claude["message"] = _message(text=json.dumps([{"role": "Data Analyst", "required_skills": ["SQL"]}]))
    r = make_client("rit").post("/api/portal/me/career/recommend", headers=auth(rit.student.user))
    assert r.status_code == 200, r.text
    row = db.query(AIUsage).one()
    assert (row.feature, row.model, row.college_id, row.user_id) == (
        "coach.careers", "claude-opus-5-5", rit.college.id, rit.student.user.id)
    assert (row.input_tokens, row.output_tokens, row.request_id) == (1000, 500, "req_test")
    assert row.cost_usd == pytest.approx(0.014)  # 1000*4 + 500*20 per million


def test_a_failed_answer_is_still_on_the_books(make_client, auth, db, rit, fake_claude):
    # Unreadable reply: the student gets a 503, but the tokens were spent.
    fake_claude["message"] = _message(text="not json at all")
    r = make_client("rit").post("/api/portal/me/career/recommend", headers=auth(rit.student.user))
    assert r.status_code == 503
    assert db.query(AIUsage).filter_by(feature="coach.careers").count() == 1


def test_the_ledger_never_breaks_the_request(make_client, auth, db, rit, fake_claude, monkeypatch):
    def broken():
        raise RuntimeError("ledger database is down")

    monkeypatch.setattr(ai_usage, "_new_session", broken)
    fake_claude["message"] = _message(text=json.dumps([{"role": "Data Analyst"}]))
    r = make_client("rit").post("/api/portal/me/career/recommend", headers=auth(rit.student.user))
    assert r.status_code == 200


def test_a_call_outside_any_request_has_no_owner(db):
    ai_usage.record(_message("claude-opus-5", searches=3), "radar.scan")
    row = db.query(AIUsage).one()
    assert row.college_id is None and row.user_id is None and row.web_searches == 3


def test_the_report_groups_spend_and_only_the_owner_reads_it(make_client, auth, db, rit, bmsce, platform_admin):
    for college, user, feature in ((rit.college, rit.student.user, "coach.plan"),
                                   (rit.college, rit.student.user, "coach.plan"),
                                   (bmsce.college, bmsce.student.user, "exam.paper")):
        db.add(AIUsage(college_id=college.id, user_id=user.id, feature=feature, model="claude-opus-5-5",
                       input_tokens=1000, output_tokens=500, cost_usd=0.014))
    db.commit()

    out = make_client("admin").get("/api/ai-usage", headers=auth(platform_admin)).json()
    assert out["calls"] == 3 and out["active_users"] == 2
    assert out["total"]["usd"] == pytest.approx(0.042)
    assert out["total"]["inr"] == pytest.approx(0.042 * settings.AI_USD_INR, abs=0.01)
    assert [f["key"] for f in out["by_feature"]] == ["coach.plan", "exam.paper"]
    assert {c["name"] for c in out["by_college"]} == {rit.college.name, bmsce.college.name}
    only_rit = make_client("admin").get("/api/ai-usage", headers=auth(platform_admin),
                                        params={"college_id": rit.college.id}).json()
    assert only_rit["calls"] == 2

    for user in (rit.head, rit.principal, rit.student.user):
        assert make_client("rit").get("/api/ai-usage", headers=auth(user)).status_code == 403
