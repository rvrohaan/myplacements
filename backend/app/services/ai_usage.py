"""The AI usage ledger: record every Claude call, and report on what it cost.

Call ``record(message, "feature.name")`` right after any Anthropic API call.
It never raises - losing a ledger row is better than failing the student's
request over bookkeeping - and it writes in its own short transaction, so the
spend survives a request that rolls back afterwards.

Who the call was for comes from the request, not from the caller: a pure-ASGI
middleware (``ActorMiddleware``) puts an empty holder in a context variable for
each request, and ``core.deps.get_current_user`` fills it in. Every AI helper
in the app runs inside a request (or a background task started by one), so none
of them needs a user or college passed down to it. Calls outside any request -
a script, a test - are recorded with no college and no user.
"""

import contextvars
import logging
from datetime import datetime, timedelta
from typing import Callable, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_usage import AIUsage

logger = logging.getLogger(__name__)

#: USD per million tokens (input, output), Anthropic list prices. Cache reads
#: bill at 0.1x input and 5-minute cache writes at 1.25x input.
PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
CACHE_READ_MULTIPLIER = 0.1
CACHE_WRITE_MULTIPLIER = 1.25
#: Web search is billed per search, on top of tokens: $10 per 1,000.
WEB_SEARCH_USD = 0.01
#: A model missing from PRICES is costed at the most expensive rate we know,
#: so an unpriced model overstates spend rather than hiding it.
_FALLBACK_PRICE = max(PRICES.values())


def cost_usd(model: str, *, input_tokens: int = 0, output_tokens: int = 0, cache_read_tokens: int = 0,
             cache_write_tokens: int = 0, web_searches: int = 0) -> float:
    price_in, price_out = PRICES.get(model, _FALLBACK_PRICE)
    usd = (
        input_tokens * price_in
        + output_tokens * price_out
        + cache_read_tokens * price_in * CACHE_READ_MULTIPLIER
        + cache_write_tokens * price_in * CACHE_WRITE_MULTIPLIER
    ) / 1_000_000
    return round(usd + web_searches * WEB_SEARCH_USD, 6)


# ---------------------------------------------------------------------------
# Who is asking
# ---------------------------------------------------------------------------

#: Per-request {"user_id", "college_id"}. A dict rather than two variables,
#: because FastAPI runs sync dependencies in a copied context: setting a
#: variable there would not reach the endpoint, but mutating a shared dict does.
_actor: contextvars.ContextVar[Optional[dict]] = contextvars.ContextVar("ai_actor", default=None)


class ActorMiddleware:
    """Gives each request an empty actor holder. Pure ASGI on purpose:
    Starlette's BaseHTTPMiddleware runs the app in a separate task, and context
    set there does not flow back reliably."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        token = _actor.set({})
        try:
            await self.app(scope, receive, send)
        finally:
            _actor.reset(token)


def set_actor(*, user_id: Optional[int], college_id: Optional[int]) -> None:
    holder = _actor.get()
    if holder is not None:
        holder.update(user_id=user_id, college_id=college_id)


# ---------------------------------------------------------------------------
# Recording
# ---------------------------------------------------------------------------


def _new_session() -> tuple[Session, bool]:
    """(session, owned). Owned sessions are committed and closed here; the
    tests swap this for one that hands back the test's own session."""
    from app.core.database import SessionLocal

    return SessionLocal(), True


def _count(usage, name: str) -> int:
    value = getattr(usage, name, None) if usage is not None else None
    return int(value) if isinstance(value, (int, float)) else 0


def record(message, feature: str) -> None:
    """Log one API response. Never raises."""
    try:
        usage = getattr(message, "usage", None)
        server = getattr(usage, "server_tool_use", None)
        row = AIUsage(
            feature=feature[:60],
            model=str(getattr(message, "model", None) or "unknown")[:60],
            input_tokens=_count(usage, "input_tokens"),
            output_tokens=_count(usage, "output_tokens"),
            cache_read_tokens=_count(usage, "cache_read_input_tokens"),
            cache_write_tokens=_count(usage, "cache_creation_input_tokens"),
            web_searches=_count(server, "web_search_requests"),
            request_id=(rid if isinstance(rid := getattr(message, "_request_id", None), str) else None),
        )
        row.cost_usd = cost_usd(
            row.model, input_tokens=row.input_tokens, output_tokens=row.output_tokens,
            cache_read_tokens=row.cache_read_tokens, cache_write_tokens=row.cache_write_tokens,
            web_searches=row.web_searches,
        )
        actor = _actor.get() or {}
        row.user_id = actor.get("user_id")
        row.college_id = actor.get("college_id")

        session, owned = _new_session()
        try:
            session.add(row)
            if owned:
                session.commit()
            else:
                session.flush()
        finally:
            if owned:
                session.close()
    except Exception:  # noqa: BLE001 - bookkeeping must never break the request
        logger.exception("ai_usage.record(%s) failed", feature)


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------


def report(db: Session, *, days: int = 30, college_id: Optional[int] = None,
           now: Optional[datetime] = None) -> dict:
    """Spend over the last ``days``: totals, by feature, by model, by college,
    by day, and the per-active-user figure a plan price has to cover."""
    now = now or datetime.utcnow()
    since = now - timedelta(days=days)
    base = db.query(AIUsage).filter(AIUsage.created_at >= since)
    if college_id is not None:
        base = base.filter(AIUsage.college_id == college_id)
    rate = settings.AI_USD_INR

    def money(usd) -> dict:
        usd = float(usd or 0)
        return {"usd": round(usd, 4), "inr": round(usd * rate, 2)}

    def grouped(column) -> list[dict]:
        rows = (base.with_entities(column, func.count(AIUsage.id), func.sum(AIUsage.cost_usd),
                                   func.sum(AIUsage.input_tokens), func.sum(AIUsage.output_tokens))
                .group_by(column).all())
        out = [{"key": k, "calls": n, **money(c), "input_tokens": int(i or 0), "output_tokens": int(o or 0)}
               for k, n, c, i, o in rows]
        return sorted(out, key=lambda r: -r["usd"])

    calls, total, users = base.with_entities(
        func.count(AIUsage.id), func.sum(AIUsage.cost_usd), func.count(func.distinct(AIUsage.user_id))
    ).one()

    by_day: dict[str, float] = {}
    for created, usd in base.with_entities(AIUsage.created_at, AIUsage.cost_usd):
        key = created.date().isoformat()
        by_day[key] = by_day.get(key, 0.0) + float(usd or 0)

    by_college = grouped(AIUsage.college_id) if college_id is None else []
    if by_college:
        from app.models.college import College

        names = {c.id: c.name for c in db.query(College).filter(
            College.id.in_([r["key"] for r in by_college if r["key"]] or [-1]))}
        for r in by_college:
            r["name"] = names.get(r["key"], "Platform-wide") if r["key"] else "Platform-wide"

    return {
        "days": days,
        "usd_inr": rate,
        "calls": int(calls or 0),
        "total": money(total),
        "active_users": int(users or 0),
        "per_active_user": money((total or 0) / users) if users else money(0),
        "by_feature": grouped(AIUsage.feature),
        "by_model": grouped(AIUsage.model),
        "by_college": by_college,
        "by_day": [{"day": d, **money(v)} for d, v in sorted(by_day.items())],
    }
