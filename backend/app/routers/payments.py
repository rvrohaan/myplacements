"""Checkout for Premium and Gold, and Cashfree's webhook.

See ``services.payments`` for the flow. The webhook is public - Cashfree
cannot sign in - so its signature is the only thing it is trusted on, and
even then the order is re-read from Cashfree before anything is granted.
"""

import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_student
from app.models.payment import PaymentOrder
from app.models.student import Student
from app.services import entitlements, payments
from app.services.payments import PaymentError

portal_router = APIRouter(prefix="/portal/me/subscription", tags=["payments"])
webhook_router = APIRouter(prefix="/payments", tags=["payments"])


class CheckoutIn(BaseModel):
    plan: Literal["premium", "gold"]
    period: Literal["month", "year"]


@portal_router.post("/checkout")
def checkout(payload: CheckoutIn, db: Session = Depends(get_db),
             student: Student = Depends(get_current_student)):
    try:
        out = payments.start_checkout(db, payments.Buyer(student=student), payload.plan, payload.period)
    except PaymentError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    db.commit()
    return out


@portal_router.post("/orders/{order_id}/confirm")
def confirm_order(order_id: str, db: Session = Depends(get_db),
                  student: Student = Depends(get_current_student)):
    order = (db.query(PaymentOrder)
             .filter(PaymentOrder.order_id == order_id, PaymentOrder.student_id == student.id).first())
    if order is None:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        paid = payments.confirm(db, order)
    except PaymentError as e:
        raise HTTPException(status_code=e.status, detail=str(e))
    db.commit()
    return {"paid": paid, "subscription": entitlements.summary(db, student)}


@webhook_router.post("/cashfree/webhook")
async def cashfree_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    if not payments.signature_ok(raw, request.headers.get("x-webhook-timestamp", ""),
                                 request.headers.get("x-webhook-signature", "")):
        raise HTTPException(status_code=400, detail="Invalid signature")
    try:
        event = json.loads(raw or b"{}")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid body")
    if event.get("type") == "PAYMENT_SUCCESS_WEBHOOK":
        order_id = ((event.get("data") or {}).get("order") or {}).get("order_id", "")
        order = db.query(PaymentOrder).filter(PaymentOrder.order_id == order_id).first()
        if order is not None:
            try:
                payments.confirm(db, order)
                db.commit()
            except PaymentError:
                # Cashfree retries a webhook that fails; let it.
                raise HTTPException(status_code=503, detail="Try again")
    # Anything else (failed attempts, unknown orders) is acknowledged and ignored.
    return {"status": "ok"}
