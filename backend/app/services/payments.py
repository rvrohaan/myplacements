"""Buying Premium or Gold through Cashfree.

The flow is Cashfree's standard one, the same as MyOBE's top-ups:

1. ``start_checkout`` records a ``PaymentOrder`` at *our* price and asks
   Cashfree for a payment session; the browser opens Cashfree's checkout with
   it. Nothing the browser sends decides what is charged or what is granted.
2. When checkout closes, the browser asks us to ``confirm``. We fetch the
   order from Cashfree ourselves - the browser's word that it paid is not
   evidence - and, if it is PAID for the right amount, ``fulfil`` it.
3. Cashfree's signed webhook does the same, for the student who closes the tab
   before step 2.

Steps 2 and 3 race, and either may repeat; ``fulfil`` grants once per order.

The buyer is a student, or an employer's company on the recruiter portal
(``Buyer``). A purchase is the buyer's own ``PlanGrant`` (source ``cashfree``). Buying the plan
you already have extends it from the day the current one ends; buying Gold on
Premium starts Gold today. Nobody can buy a plan below what they already have,
or one their college already gives them.
"""

import base64
import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.links import recruiter_url, student_url, tenant_url
from app.core.timeutil import local_today
from app.models.college import College
from app.models.entitlement import CASHFREE, GOLD, PREMIUM, RANK, PlanGrant
from app.models.hiring import HiringOrg
from app.models.payment import CREATED, PAID, PaymentOrder
from app.models.student import Student
from app.models.user import User
from app.services import entitlements

logger = logging.getLogger(__name__)

API_VERSION = "2023-08-01"
#: period -> months it buys.
PERIODS = {"month": 1, "year": 12}
_LABEL = {PREMIUM: "Premium", GOLD: "Gold"}


class PaymentError(Exception):
    """Something the student should be told. ``status`` is the HTTP code."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def configured() -> bool:
    return bool(settings.CASHFREE_APP_ID.strip() and settings.CASHFREE_SECRET_KEY.strip())


def _base_and_mode() -> tuple[str, str]:
    if settings.CASHFREE_ENV.strip().upper() == "PROD":
        return "https://api.cashfree.com/pg", "production"
    return "https://sandbox.cashfree.com/pg", "sandbox"


def _cashfree(method: str, path: str, json: Optional[dict] = None) -> tuple[int, dict]:
    """One call to Cashfree's PG API. The seam tests replace."""
    base, _ = _base_and_mode()
    headers = {
        "x-client-id": settings.CASHFREE_APP_ID.strip(),
        "x-client-secret": settings.CASHFREE_SECRET_KEY.strip(),
        "x-api-version": API_VERSION,
        "Content-Type": "application/json",
    }
    try:
        resp = httpx.request(method, f"{base}{path}", json=json, headers=headers, timeout=30)
        return resp.status_code, resp.json()
    except Exception:
        logger.exception("Cashfree %s %s failed", method, path)
        return 0, {}


@dataclass
class Buyer:
    """Who a plan is for: a student, or an employer's company on the recruiter
    portal. Everything that differs between the two lives here, so the order,
    confirmation and grant logic below is written once."""

    student: Optional[Student] = None
    org: Optional[HiringOrg] = None
    #: The person paying - the student, or the HR user buying for their company.
    payer: Optional[User] = None

    @property
    def tag(self) -> str:
        return f"student_{self.student.id}" if self.student else f"org_{self.org.id}"

    def grant_filter(self):
        return PlanGrant.student_id == self.student.id if self.student else PlanGrant.org_id == self.org.id

    def order_owner(self) -> dict:
        return {"student_id": self.student.id} if self.student else {"org_id": self.org.id}

    def plan_of(self, db: Session, today: date) -> dict:
        if self.student:
            return entitlements.plan_of(db, self.student, today)
        from app.services import talent

        return talent.plan_of(db, self.org, today)

    def price(self, plan: str, period: str) -> int:
        if self.student:
            return int(entitlements.PRICES_INR[plan][period])
        from app.services import talent

        return int(talent.PRICES_INR[plan][period])

    def return_url(self, db: Session, order_id: str) -> str:
        if self.org:
            return recruiter_url(f"/plan?order_id={order_id}")
        path = f"/portal/subscription?order_id={order_id}"
        if self.student.college_id is None:
            return student_url(path)
        return tenant_url(db.get(College, self.student.college_id), path)


def buyer_of(db: Session, order: PaymentOrder) -> Buyer:
    if order.student_id:
        return Buyer(student=db.get(Student, order.student_id))
    return Buyer(org=db.get(HiringOrg, order.org_id))


def _own_runs(db: Session, buyer: Buyer, plan: str) -> list[PlanGrant]:
    return (db.query(PlanGrant)
            .filter(buyer.grant_filter(), PlanGrant.plan == plan, PlanGrant.revoked_at.is_(None))
            .all())


def _starts_on(db: Session, buyer: Buyer, plan: str, today: date) -> date:
    """Today, or the day after this plan's current run (the buyer's own) ends."""
    last = None
    for g in _own_runs(db, buyer, plan):
        if g.ends_on is not None and g.ends_on >= today and (last is None or g.ends_on > last):
            last = g.ends_on
    return last + timedelta(days=1) if last else today


def why_not(db: Session, buyer: Buyer, plan: str, today: Optional[date] = None) -> Optional[str]:
    """Why this buyer cannot buy ``plan`` now, or None if they can."""
    today = today or local_today()
    if plan not in _LABEL:
        return "That plan can't be bought."
    current = buyer.plan_of(db, today)
    if RANK[current["plan"]] > RANK[plan]:
        return f"You're already on {current['plan'].title()}."
    if current["plan"] == plan and current["source"] == "college":
        return f"Your college already gives you {_LABEL[plan]}."
    if any(g.ends_on is None and g.starts_on <= today for g in _own_runs(db, buyer, plan)):
        return f"You already have {_LABEL[plan]} with no end date."
    return None


def offers(db: Session, buyer: Buyer, today: Optional[date] = None) -> dict:
    """What the portal may offer to sell: {"enabled", "plans": {plan: {"reason", "starts_on"}}}."""
    today = today or local_today()
    out = {}
    for plan in (PREMIUM, GOLD):
        reason = why_not(db, buyer, plan, today)
        start = _starts_on(db, buyer, plan, today) if reason is None else None
        out[plan] = {"reason": reason, "starts_on": start.isoformat() if start else None}
    return {"enabled": configured(), "plans": out}


def purchases(db: Session, buyer: Buyer) -> list[dict]:
    rows = (db.query(PaymentOrder)
            .filter(PaymentOrder.student_id == buyer.student.id if buyer.student
                    else PaymentOrder.org_id == buyer.org.id, PaymentOrder.status == PAID)
            .order_by(PaymentOrder.paid_at.desc()).limit(20).all())
    return [{"order_id": o.order_id, "plan": o.plan, "period": o.period, "amount_inr": o.amount_inr,
             "paid_at": o.paid_at.isoformat() if o.paid_at else None} for o in rows]


def start_checkout(db: Session, buyer: Buyer, plan: str, period: str) -> dict:
    if not configured():
        raise PaymentError("Online payment isn't available yet. Please try again later.", 503)
    if period not in PERIODS:
        raise PaymentError("Choose monthly or yearly.")
    reason = why_not(db, buyer, plan)
    if reason:
        raise PaymentError(reason, 409)

    payer = buyer.payer or (buyer.student.user if buyer.student else None)
    prefix = f"mp{buyer.student.id}" if buyer.student else f"mo{buyer.org.id}"
    order = PaymentOrder(order_id=f"{prefix}-{secrets.token_hex(8)}", **buyer.order_owner(),
                         plan=plan, period=period, amount_inr=buyer.price(plan, period), status=CREATED)

    meta: dict = {}
    # Cashfree accepts only https callbacks, so local development (http) does
    # without them: the modal hands control back to the page either way.
    if settings.LINK_SCHEME == "https":
        meta["return_url"] = buyer.return_url(db, order.order_id)
        meta["notify_url"] = f"https://{settings.BASE_DOMAIN}/api/payments/cashfree/webhook"
    what = f"{_LABEL[plan]}, 1 {period}" if buyer.student else f"Recruiter {_LABEL[plan]} for {buyer.org.name}, 1 {period}"
    payload = {
        "order_id": order.order_id,
        "order_amount": float(order.amount_inr),
        "order_currency": "INR",
        "customer_details": {
            "customer_id": buyer.tag,
            "customer_email": payer.email,
            "customer_name": payer.full_name,
            # Required by Cashfree; we hold no phone numbers. Checkout asks for
            # one where the payment method needs it.
            "customer_phone": "9999999999",
        },
        "order_note": f"MyPlacement.AI {what}"[:200],
        "order_tags": {"buyer": buyer.tag, "plan": plan, "period": period},
        **({"order_meta": meta} if meta else {}),
    }
    status, body = _cashfree("POST", "/orders", payload)
    if status not in (200, 201) or not body.get("payment_session_id"):
        logger.warning("Cashfree refused order %s: %s %s", order.order_id, status, body.get("message"))
        raise PaymentError("Could not start the payment. Please try again.", 502)
    # Recorded only once Cashfree has the order: the session id that lets the
    # buyer pay is never handed out before this row exists.
    db.add(order)
    db.flush()

    _, mode = _base_and_mode()
    return {"order_id": order.order_id, "payment_session_id": body["payment_session_id"], "mode": mode,
            "plan": plan, "period": period, "amount_inr": order.amount_inr}


def fulfil(db: Session, order: PaymentOrder, cf_order: dict) -> bool:
    """Grant the plan for a paid order, once. ``cf_order`` is Cashfree's view
    of the order, fetched by us. Returns whether the order is now paid."""
    order = (db.query(PaymentOrder).filter(PaymentOrder.id == order.id)
             .with_for_update().one())
    if order.status == PAID:
        return True
    if cf_order.get("order_status") != "PAID":
        return False
    if abs(float(cf_order.get("order_amount") or 0) - order.amount_inr) > 0.001 \
            or (cf_order.get("order_currency") or "INR") != "INR":
        logger.error("Cashfree order %s paid %s %s, expected INR %s - not granted",
                     order.order_id, cf_order.get("order_currency"), cf_order.get("order_amount"), order.amount_inr)
        return False

    buyer = buyer_of(db, order)
    today = local_today()
    start = _starts_on(db, buyer, order.plan, today)
    grant = PlanGrant(**buyer.order_owner(), plan=order.plan, starts_on=start,
                      ends_on=entitlements.add_months(start, PERIODS[order.period]),
                      source=CASHFREE, note=f"Cashfree order {order.order_id}, ₹{order.amount_inr}")
    db.add(grant)
    db.flush()
    order.status = PAID
    order.paid_at = datetime.utcnow()
    order.grant_id = grant.id
    db.flush()
    return True


def _latest_payment_id(order_id: str) -> Optional[str]:
    status, body = _cashfree("GET", f"/orders/{order_id}/payments")
    if status != 200 or not isinstance(body, list):
        return None
    for p in body:
        if p.get("payment_status") == "SUCCESS":
            return str(p.get("cf_payment_id"))
    return None


def confirm(db: Session, order: PaymentOrder) -> bool:
    """Ask Cashfree how the order stands and fulfil it if paid."""
    if order.status == PAID:
        return True
    if not configured():
        raise PaymentError("Online payment isn't available yet.", 503)
    status, body = _cashfree("GET", f"/orders/{order.order_id}")
    if status != 200:
        raise PaymentError("Could not check the payment with Cashfree. Please try again.", 502)
    paid = fulfil(db, order, body)
    if paid and not order.cf_payment_id:
        order.cf_payment_id = _latest_payment_id(order.order_id)
    return paid


def signature_ok(raw: bytes, timestamp: str, signature: str) -> bool:
    """Cashfree's webhook signature: base64(HMAC-SHA256(timestamp + body))."""
    secret = (settings.CASHFREE_WEBHOOK_SECRET or settings.CASHFREE_SECRET_KEY).strip()
    if not secret or not timestamp or not signature:
        return False
    expected = base64.b64encode(hmac.new(secret.encode(), timestamp.encode() + raw, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(expected, signature)
