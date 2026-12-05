"""Public "Contact us" form on the marketing site.

Open to anyone, so it is a potential spam relay: the recipient is fixed in
settings and never taken from the request, the body is escaped before it goes
into the HTML part, a hidden honeypot field catches the simpler bots, and one
IP gets a handful of messages an hour. Mirrors the form MyOBE serves at
/contact, which exists for the same payment-gateway verification reason.
"""

import logging
import time
from html import escape

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services import notifications

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/contact", tags=["contact"])

#: Messages one address/IP may send per window, and the window in seconds.
_MAX_PER_WINDOW = 5
_WINDOW_SECONDS = 3600
#: ip -> timestamps of its recent accepted messages. In-process and therefore
#: per worker, which is enough to blunt a script without a shared store.
_recent: dict[str, list[float]] = {}


def _throttled(ip: str) -> bool:
    now = time.time()
    hits = [t for t in _recent.get(ip, []) if now - t < _WINDOW_SECONDS]
    _recent[ip] = hits
    if len(hits) >= _MAX_PER_WINDOW:
        return True
    hits.append(now)
    # Drop idle entries so the map cannot grow without bound.
    if len(_recent) > 2000:
        for key in [k for k, v in _recent.items() if not v]:
            _recent.pop(key, None)
    return False


class ContactMessage(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=200)
    phone: str = Field(default="", max_length=30)
    message: str = Field(min_length=1, max_length=5000)
    #: Honeypot. A human never sees this field, so anything in it is a bot.
    website: str = ""


def _looks_like_email(address: str) -> bool:
    if address.count("@") != 1:
        return False
    local, _, domain = address.partition("@")
    return bool(local) and "." in domain and not domain.endswith(".")


@router.post("")
def submit(body: ContactMessage, request: Request):
    """Email one message to support. Always 200 for a bot; real failures say so."""
    if body.website.strip():
        # Say nothing useful: a bot that learns it was caught just tries again.
        return {"ok": True}

    name = body.name.strip()
    email = body.email.strip()
    phone = body.phone.strip()
    message = body.message.strip()
    if not name or not email or not message:
        return {"ok": False, "error": "Please fill in your name, email and message."}
    if not _looks_like_email(email):
        return {"ok": False, "error": "That doesn’t look like an email address — check for a typo."}

    ip = (request.client.host if request.client else "") or "unknown"
    if _throttled(ip):
        return {"ok": False, "error": "That’s a few messages in a short time. Try again later, or email us directly."}

    to = settings.SUPPORT_EMAIL.strip()
    subject = f"Contact form: {name}"
    rows = [("Name", name), ("Email", email), ("Phone", phone or "—")]
    html = (
        "<h2>New message from the MyJobCoach contact form</h2>"
        + "".join(f"<p><strong>{label}:</strong> {escape(value)}</p>" for label, value in rows)
        + "<p><strong>Message:</strong></p>"
        + f"<p style='white-space:pre-wrap'>{escape(message)}</p>"
    )
    text = "\n".join([f"{label}: {value}" for label, value in rows] + ["", message])

    status = notifications.send_email(to, subject, html, text, reply_to=email)
    if status == notifications.SENT:
        return {"ok": True}
    # Nothing was delivered, so don't let the page claim it was.
    logger.error("Contact form message to %s not delivered (%s)", to, status)
    return {
        "ok": False,
        "error": f"Sorry, we couldn’t send your message just now. Please email {to} directly.",
    }
