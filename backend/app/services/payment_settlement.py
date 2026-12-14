from datetime import datetime, timezone

from app.models.fee import FeeObligation
from app.models.payment import Payment
from app.models.payment_order import PaymentOrder
from app.models.webhook_event import WebhookEvent
from app.services.fee_state import compute_fee_status
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select


def settle_gateway_payment(
    *,
    session: Session,
    school_id: int,
    fee_id: int,
    payment_order_id: int,
    gateway_provider: str,
    gateway_order_id: str,
    gateway_payment_id: str,
    captured_amount: int,
    currency: str,
    recorded_by_user_id: int | None = None,
    webhook_event: WebhookEvent | None = None,
) -> tuple[Payment, bool]:
    """Idempotently settle a verified gateway capture using fixed lock order: FeeObligation -> PaymentOrder."""
    fee_db = session.exec(
        select(FeeObligation).where(FeeObligation.id == fee_id).with_for_update()
    ).first()
    if not fee_db or fee_db.school_id != school_id or fee_db.id is None:
        raise HTTPException(404, detail="Fee record not found")

    order_db = session.exec(
        select(PaymentOrder).where(PaymentOrder.id == payment_order_id).with_for_update()
    ).first()
    if (
        not order_db
        or order_db.school_id != school_id
        or order_db.fee_id != fee_db.id
        or order_db.gateway_provider != gateway_provider
        or order_db.gateway_order_id != gateway_order_id
    ):
        raise HTTPException(404, detail="Payment order not found")

    existing_payment = session.exec(
        select(Payment).where(
            Payment.gateway_provider == gateway_provider,
            Payment.gateway_payment_id == gateway_payment_id,
        )
    ).first()
    if existing_payment is not None:
        if (
            existing_payment.school_id != school_id
            or existing_payment.fee_id != fee_db.id
        ):
            raise HTTPException(409, detail="Gateway payment ID belongs to another record")
        if order_db.status != "PAID":
            order_db.status = "PAID"
            session.add(order_db)
        if webhook_event is not None:
            _attach_webhook_event_if_missing(session, webhook_event)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
        session.refresh(existing_payment)
        return existing_payment, False

    if captured_amount != order_db.expected_amount or currency.upper() != order_db.currency.upper():
        raise HTTPException(
            400, detail="Captured gateway amount or currency does not match payment order"
        )
    if order_db.status == "PAID":
        raise HTTPException(409, detail="Payment order is already settled")
    if fee_db.fee_status == "cancelled":
        raise HTTPException(409, detail="Cannot pay a cancelled fee")

    existing_payments = session.exec(
        select(Payment).where(
            Payment.fee_id == fee_db.id,
            Payment.status == "SUCCESS",
        )
    ).all()
    already_paid = sum(p.amount for p in existing_payments)
    remaining_due = fee_db.fee_amount - already_paid
    if captured_amount > remaining_due:
        # shortcut: raises 409 on late overpayment until 16.6 Part 4 adds OVERPAYMENT_REFUND_NEEDED
        raise HTTPException(409, detail="Captured payment exceeds remaining fee balance")

    paid_now = datetime.now(timezone.utc)
    fee_db.fee_status = compute_fee_status(
        already_paid + captured_amount, fee_db.fee_amount
    )
    order_db.status = "PAID"
    payment = Payment(
        amount=captured_amount,
        date_time=paid_now.isoformat(),
        paid_at=paid_now,
        fee_id=fee_db.id,
        student_id=fee_db.student_id,
        school_id=fee_db.school_id,
        status="SUCCESS",
        payment_mode="gateway",
        gateway_provider=gateway_provider,
        gateway_order_id=gateway_order_id,
        gateway_payment_id=gateway_payment_id,
        recorded_by_user_id=recorded_by_user_id,
    )
    session.add(fee_db)
    session.add(order_db)
    session.add(payment)
    if webhook_event is not None:
        _attach_webhook_event_if_missing(session, webhook_event)

    try:
        session.commit()
        session.refresh(payment)
        return payment, True
    except IntegrityError:
        session.rollback()
        replay = session.exec(
            select(Payment).where(
                Payment.gateway_provider == gateway_provider,
                Payment.gateway_payment_id == gateway_payment_id,
            )
        ).first()
        if (
            replay is not None
            and replay.school_id == school_id
            and replay.fee_id == fee_db.id
        ):
            return replay, False
        raise HTTPException(409, detail="Duplicate gateway payment settlement conflict")


def _attach_webhook_event_if_missing(
    session: Session, webhook_event: WebhookEvent
) -> None:
    existing_event = session.exec(
        select(WebhookEvent).where(
            WebhookEvent.provider == webhook_event.provider,
            WebhookEvent.school_id == webhook_event.school_id,
            WebhookEvent.event_id == webhook_event.event_id,
        )
    ).first()
    if existing_event is None:
        session.add(webhook_event)
