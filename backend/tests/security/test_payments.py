"""Buying Premium and Gold through Cashfree.

Money is involved, so the edges are what matter: we charge our price, not the
browser's; a plan is granted only on Cashfree's own word that the order is
paid, for the right amount, and only once however many confirmations and
webhooks arrive; nobody can confirm another student's order; and a forged
webhook grants nothing.
"""

import base64
import hashlib
import hmac
import json
from datetime import date, timedelta

import pytest

from app.core.config import settings
from app.core.timeutil import local_today
from app.models.entitlement import CASHFREE, GOLD, PREMIUM, PlanGrant
from app.models.payment import PAID, PaymentOrder
from app.services import entitlements, payments

CHECKOUT = "/api/portal/me/subscription/checkout"
WEBHOOK = "/api/payments/cashfree/webhook"


class FakeCashfree:
    """Stands in for Cashfree's API: remembers the orders it was sent and
    reports whatever status a test sets."""

    def __init__(self):
        self.orders: dict[str, dict] = {}
        self.refuse = False

    def __call__(self, method, path, json=None):
        if method == "POST" and path == "/orders":
            if self.refuse:
                return 400, {"message": "bad request"}
            self.orders[json["order_id"]] = {**json, "order_status": "ACTIVE"}
            return 200, {"order_id": json["order_id"], "payment_session_id": "session_" + json["order_id"]}
        if method == "GET" and path.endswith("/payments"):
            return 200, [{"payment_status": "SUCCESS", "cf_payment_id": 555}]
        if method == "GET":
            order = self.orders.get(path.rsplit("/", 1)[-1])
            return (200, order) if order else (404, {"message": "not found"})
        raise AssertionError(f"unexpected Cashfree call {method} {path}")

    def pay(self, order_id, amount=None):
        self.orders[order_id]["order_status"] = "PAID"
        if amount is not None:
            self.orders[order_id]["order_amount"] = amount


@pytest.fixture
def cashfree(monkeypatch):
    monkeypatch.setattr(settings, "CASHFREE_APP_ID", "TEST-app")
    monkeypatch.setattr(settings, "CASHFREE_SECRET_KEY", "TEST-secret")
    fake = FakeCashfree()
    monkeypatch.setattr(payments, "_cashfree", fake)
    return fake


def _buy(c, h, plan="premium", period="year"):
    r = c.post(CHECKOUT, headers=h, json={"plan": plan, "period": period})
    assert r.status_code == 200, r.text
    return r.json()


def _confirm(c, h, order_id):
    return c.post(f"/api/portal/me/subscription/orders/{order_id}/confirm", headers=h)


def _signed(body: dict, secret="TEST-secret"):
    raw = json.dumps(body).encode()
    ts = "1731571200"
    sig = base64.b64encode(hmac.new(secret.encode(), ts.encode() + raw, hashlib.sha256).digest()).decode()
    return raw, {"x-webhook-timestamp": ts, "x-webhook-signature": sig, "Content-Type": "application/json"}


def test_checkout_is_off_without_keys(make_client, auth, rit):
    r = make_client("rit").post(CHECKOUT, headers=auth(rit.student.user), json={"plan": "gold", "period": "month"})
    assert r.status_code == 503
    view = make_client("rit").get("/api/portal/me/subscription", headers=auth(rit.student.user)).json()
    assert view["checkout"]["enabled"] is False


def test_we_charge_our_price_whatever_the_browser_sends(make_client, auth, db, rit, cashfree):
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(CHECKOUT, headers=h, json={"plan": "gold", "period": "year", "order_amount": 1, "amount_inr": 1})
    out = r.json()
    assert out["amount_inr"] == 1999 and out["payment_session_id"] and out["mode"] == "sandbox"
    assert cashfree.orders[out["order_id"]]["order_amount"] == 1999.0
    order = db.query(PaymentOrder).filter_by(order_id=out["order_id"]).one()
    assert (order.student_id, order.plan, order.period, order.status) == (rit.student.id, GOLD, "year", "created")


def test_unpaid_order_grants_nothing(make_client, auth, db, rit, cashfree):
    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h)
    r = _confirm(c, h, out["order_id"])
    assert r.status_code == 200 and r.json()["paid"] is False
    assert entitlements.plan_of(db, rit.student)["plan"] == "free"


def test_paid_order_grants_the_plan_once(make_client, auth, db, rit, cashfree):
    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h, "premium", "month")
    cashfree.pay(out["order_id"])
    r = _confirm(c, h, out["order_id"])
    assert r.status_code == 200 and r.json()["paid"] is True
    assert r.json()["subscription"]["plan"] == PREMIUM
    assert _confirm(c, h, out["order_id"]).json()["paid"] is True

    grants = db.query(PlanGrant).filter_by(student_id=rit.student.id).all()
    assert len(grants) == 1
    today = local_today()
    assert (grants[0].plan, grants[0].source, grants[0].starts_on) == (PREMIUM, CASHFREE, today)
    assert grants[0].ends_on == entitlements.add_months(today, 1)
    order = db.query(PaymentOrder).filter_by(order_id=out["order_id"]).one()
    assert (order.status, order.grant_id, order.cf_payment_id) == (PAID, grants[0].id, "555")
    purchases = c.get("/api/portal/me/subscription", headers=h).json()["purchases"]
    assert [p["amount_inr"] for p in purchases] == [149]


def test_wrong_amount_is_not_granted(make_client, auth, db, rit, cashfree):
    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h, "gold", "year")
    cashfree.pay(out["order_id"], amount=1.0)
    assert _confirm(c, h, out["order_id"]).json()["paid"] is False
    assert db.query(PlanGrant).filter_by(student_id=rit.student.id).count() == 0


def test_nobody_confirms_another_students_order(make_client, auth, db, rit, cashfree):
    from tests import factories

    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h)
    cashfree.pay(out["order_id"])
    other = factories.make_student(db, college=rit.college, roll_number="rit-002")
    assert _confirm(c, auth(other.user), out["order_id"]).status_code == 404
    assert db.query(PlanGrant).filter_by(student_id=other.id).count() == 0


def test_renewing_extends_from_the_end_of_the_current_run(make_client, auth, db, rit, cashfree):
    today = local_today()
    db.add(PlanGrant(student_id=rit.student.id, plan=PREMIUM, starts_on=today, ends_on=today + timedelta(days=10)))
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    view = c.get("/api/portal/me/subscription", headers=h).json()
    assert view["checkout"]["plans"]["premium"]["starts_on"] == (today + timedelta(days=11)).isoformat()
    out = _buy(c, h, "premium", "year")
    cashfree.pay(out["order_id"])
    _confirm(c, h, out["order_id"])
    new = db.query(PlanGrant).filter_by(student_id=rit.student.id, source=CASHFREE).one()
    assert new.starts_on == today + timedelta(days=11)
    assert new.ends_on == entitlements.add_months(today + timedelta(days=11), 12)


def test_upgrading_to_gold_starts_today(make_client, auth, db, rit, cashfree):
    today = local_today()
    db.add(PlanGrant(student_id=rit.student.id, plan=PREMIUM, starts_on=today, ends_on=today + timedelta(days=100)))
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h, "gold", "month")
    cashfree.pay(out["order_id"])
    _confirm(c, h, out["order_id"])
    assert entitlements.plan_of(db, rit.student)["plan"] == GOLD


def test_no_buying_below_your_plan_or_what_your_college_gives(make_client, auth, db, rit, cashfree):
    db.add(PlanGrant(college_id=rit.college.id, plan=PREMIUM, starts_on=date(2000, 1, 1)))
    db.commit()
    c, h = make_client("rit"), auth(rit.student.user)
    r = c.post(CHECKOUT, headers=h, json={"plan": "premium", "period": "year"})
    assert r.status_code == 409 and "college already gives you Premium" in r.json()["detail"]
    assert c.post(CHECKOUT, headers=h, json={"plan": "gold", "period": "year"}).status_code == 200

    db.add(PlanGrant(student_id=rit.student.id, plan=GOLD, starts_on=date(2000, 1, 1)))
    db.commit()
    r = c.post(CHECKOUT, headers=h, json={"plan": "premium", "period": "month"})
    assert r.status_code == 409 and "already on Gold" in r.json()["detail"]


def test_cashfree_refusing_the_order_is_a_clean_error(make_client, auth, db, rit, cashfree):
    cashfree.refuse = True
    r = make_client("rit").post(CHECKOUT, headers=auth(rit.student.user), json={"plan": "gold", "period": "year"})
    assert r.status_code == 502
    assert db.query(PaymentOrder).count() == 0


def test_the_webhook_grants_when_the_tab_was_closed(make_client, auth, db, rit, cashfree):
    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h, "gold", "year")
    cashfree.pay(out["order_id"])
    raw, headers = _signed({"type": "PAYMENT_SUCCESS_WEBHOOK", "data": {"order": {"order_id": out["order_id"]}}})
    api = make_client()
    assert api.post(WEBHOOK, content=raw, headers=headers).status_code == 200
    assert api.post(WEBHOOK, content=raw, headers=headers).status_code == 200  # Cashfree retries
    assert db.query(PlanGrant).filter_by(student_id=rit.student.id).count() == 1
    assert entitlements.plan_of(db, rit.student)["plan"] == GOLD


def test_a_forged_webhook_grants_nothing(make_client, auth, db, rit, cashfree):
    c, h = make_client("rit"), auth(rit.student.user)
    out = _buy(c, h, "gold", "year")
    body = {"type": "PAYMENT_SUCCESS_WEBHOOK", "data": {"order": {"order_id": out["order_id"]}}}
    raw, headers = _signed(body, secret="not-the-secret")
    assert make_client().post(WEBHOOK, content=raw, headers=headers).status_code == 400
    # Even correctly signed, an order Cashfree hasn't been paid for stays unpaid.
    raw, headers = _signed(body)
    assert make_client().post(WEBHOOK, content=raw, headers=headers).status_code == 200
    assert db.query(PlanGrant).filter_by(student_id=rit.student.id).count() == 0


def test_a_student_with_no_college_can_buy(make_client, auth, db, cashfree):
    from datetime import datetime

    from app.models.student import Student
    from app.models.user import User, UserRole

    user = User(email="asha@example.com", full_name="Asha Rao", hashed_password="x", role=UserRole.STUDENT,
                college_id=None, is_active=True, email_verified_at=datetime.utcnow())
    db.add(user)
    db.flush()
    student = Student(user_id=user.id, college_id=None, roll_number=None, branch="Commerce", batch_year=2027)
    db.add(student)
    db.commit()
    c, h = make_client("students"), auth(student.user)
    out = _buy(c, h, "premium", "year")
    cashfree.pay(out["order_id"])
    assert _confirm(c, h, out["order_id"]).json()["paid"] is True
    assert entitlements.plan_of(db, student)["plan"] == PREMIUM
