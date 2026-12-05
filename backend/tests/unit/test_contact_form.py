"""The public contact form: open to anyone, so the guards matter more than the
happy path. Email itself is stubbed - conftest leaves RESEND_API_KEY empty, so
the real sender would only ever return SKIPPED.
"""

import pytest

from app.routers import contact as contact_router
from app.services import notifications


@pytest.fixture(autouse=True)
def clear_throttle():
    contact_router._recent.clear()
    yield
    contact_router._recent.clear()


@pytest.fixture
def sent(monkeypatch):
    """Capture what would have been emailed."""
    calls = []

    def fake_send(to, subject, html, text, reply_to=None):
        calls.append({"to": to, "subject": subject, "html": html, "text": text, "reply_to": reply_to})
        return notifications.SENT

    monkeypatch.setattr(notifications, "send_email", fake_send)
    return calls


BODY = {"name": "Asha R", "email": "asha@example.com", "phone": "9999999999", "message": "Hello there"}


def test_sends_one_email_to_support(client, sent):
    r = client.post("/api/contact", json=BODY)
    assert r.status_code == 200
    assert r.json() == {"ok": True}
    assert len(sent) == 1
    assert sent[0]["to"] == "help@myjobcoach.in"
    # Replies go to whoever wrote in, not the no-reply From address.
    assert sent[0]["reply_to"] == "asha@example.com"
    assert "Hello there" in sent[0]["text"]


def test_recipient_cannot_be_set_by_the_caller(client, sent):
    client.post("/api/contact", json={**BODY, "to": "attacker@example.com"})
    assert sent[0]["to"] == "help@myjobcoach.in"


def test_honeypot_is_accepted_silently_and_sends_nothing(client, sent):
    r = client.post("/api/contact", json={**BODY, "website": "http://spam.example"})
    assert r.json() == {"ok": True}
    assert sent == []


def test_rejects_a_bad_email_address(client, sent):
    r = client.post("/api/contact", json={**BODY, "email": "not-an-address"})
    assert r.json()["ok"] is False
    assert sent == []


def test_rejects_an_empty_message(client, sent):
    r = client.post("/api/contact", json={**BODY, "message": "   "})
    assert r.json()["ok"] is False
    assert sent == []


def test_html_part_escapes_what_was_typed(client, sent):
    client.post("/api/contact", json={**BODY, "message": "<script>alert(1)</script>"})
    assert "<script>" not in sent[0]["html"]
    assert "&lt;script&gt;" in sent[0]["html"]


def test_throttles_one_sender_after_a_burst(client, sent):
    for _ in range(contact_router._MAX_PER_WINDOW):
        assert client.post("/api/contact", json=BODY).json() == {"ok": True}
    blocked = client.post("/api/contact", json=BODY)
    assert blocked.json()["ok"] is False
    assert len(sent) == contact_router._MAX_PER_WINDOW


def test_says_so_when_delivery_fails(client, monkeypatch):
    monkeypatch.setattr(notifications, "send_email", lambda *a, **k: notifications.FAILED)
    r = client.post("/api/contact", json=BODY)
    assert r.json()["ok"] is False
    assert "help@myjobcoach.in" in r.json()["error"]
