"""Why an opportunity scan that worked still found nothing.

"0 found" on its own cannot tell a quiet day from web search being switched
off, so an empty run records one of these reasons and the radar shows it.
"""
from types import SimpleNamespace

from app.services import ai_service
from app.services.job_scan import empty_scan_reason


def test_search_errors_win():
    reason = empty_scan_reason({"searches": 3, "tool_errors": ["unavailable", "unavailable"]})
    assert "Web search failed (unavailable)" in reason


def test_no_searches_points_at_the_org_setting():
    assert "ran no web searches" in empty_scan_reason({"searches": 0, "tool_errors": []})


def test_unreadable_answer():
    reason = empty_scan_reason({"searches": 4, "tool_errors": [], "answer_parsed": False})
    assert "could not be read" in reason


def test_quiet_day():
    reason = empty_scan_reason({"searches": 6, "tool_errors": [], "answer_parsed": True})
    assert reason == "6 searches ran; nothing posted in the last 24 hours qualified."


def test_tool_error_codes_reads_error_objects_only():
    ok = SimpleNamespace(type="web_search_tool_result", content=[SimpleNamespace(url="https://a.example")])
    failed = SimpleNamespace(type="web_search_tool_result",
                             content=SimpleNamespace(type="web_search_tool_result_error", error_code="max_uses_exceeded"))
    fetch_failed = SimpleNamespace(type="web_fetch_tool_result", content={"error_code": "url_not_accessible"})
    text = SimpleNamespace(type="text", text="[]")
    assert ai_service._tool_error_codes([ok, failed, fetch_failed, text]) == ["max_uses_exceeded", "url_not_accessible"]


def test_answer_parsed_tells_empty_list_from_prose():
    assert ai_service._answer_parsed([SimpleNamespace(type="text", text="[]")]) is True
    assert ai_service._answer_parsed([SimpleNamespace(type="text", text="I could not find any.")]) is False
