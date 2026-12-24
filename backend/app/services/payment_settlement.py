from datetime import datetime, timezone

from app.models.fee import FeeObligation
from app.models.payment import Payment
from app.models.payment_order import PaymentOrder
from app.models.webhook_event import WebhookEvent
from app.services.audit import record_audit_log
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
    request_id: str | None = None,
    allow_expired_order: bool = False,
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
        if existing_payment.status == "OVERPAYMENT_REFUND_NEEDED":
            target_order_status = "OVERPAYMENT_REFUND_NEEDED"
        elif existing_payment.status in {"REVERSED", "REFUNDED"}:
            target_order_status = existing_payment.status
        else:
            target_order_status = "PAID"
        if order_db.status != target_order_status:
            order_db.status = target_order_status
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
    if order_db.status in {"PAID", "OVERPAYMENT_REFUND_NEEDED", "REVERSED", "REFUNDED"}:
        raise HTTPException(409, detail="Payment order is already settled")
    if not allow_expired_order:
        # Browser-verify path only: stale checkout sessions must not settle.
        # Webhook/reconciliation pass allow_expired_order=True because a
        # gateway capture is real money that must be recorded, not dropped.
        expires_at = order_db.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if order_db.status == "EXPIRED" or datetime.now(timezone.utc) >= expires_at:
            if order_db.status in {"CREATED", "PENDING"}:
                order_db.status = "EXPIRED"
                session.add(order_db)
                session.commit()
            raise HTTPException(409, detail="Payment order has expired")

    existing_payments = session.exec(
        select(Payment).where(
            Payment.fee_id == fee_db.id,
            Payment.status == "SUCCESS",
        )
    ).all()
    already_paid = sum(p.amount for p in existing_payments)
    remaining_due = fee_db.fee_amount - already_paid
    is_overpayment = (
        fee_db.fee_status == "cancelled" or captured_amount > remaining_due
    )

    paid_now = datetime.now(timezone.utc)
    prior_fee_status = fee_db.fee_status
    prior_order_status = order_db.status
    if is_overpayment:
        # Preserve captured money for refund review without over-crediting the fee balance.
        order_db.status = "OVERPAYMENT_REFUND_NEEDED"
        payment_status = "OVERPAYMENT_REFUND_NEEDED"
    else:
        fee_db.fee_status = compute_fee_status(
            already_paid + captured_amount, fee_db.fee_amount
        )
        session.add(fee_db)
        order_db.status = "PAID"
        payment_status = "SUCCESS"

    payment = Payment(
        amount=captured_amount,
        date_time=paid_now.isoformat(),
        paid_at=paid_now,
        fee_id=fee_db.id,
        student_id=fee_db.student_id,
        school_id=fee_db.school_id,
        status=payment_status,
        payment_mode="gateway",
        gateway_provider=gateway_provider,
        gateway_order_id=gateway_order_id,
        gateway_payment_id=gateway_payment_id,
        recorded_by_user_id=recorded_by_user_id,
    )
    session.add(order_db)
    session.add(payment)
    if webhook_event is not None:
        _attach_webhook_event_if_missing(session, webhook_event)

    try:
        session.flush()
        if payment.id is None:
            raise RuntimeError("Missing persisted Payment ID for audit log")
        record_audit_log(
            session,
            school_id=fee_db.school_id,
            actor_user_id=recorded_by_user_id,
            action=(
                "payment.webhook_settled"
                if webhook_event is not None
                else "payment.gateway_verified"
            ),
            entity_type="payment",
            entity_id=payment.id,
            before_data={
                "fee_status": prior_fee_status,
                "order_status": prior_order_status,
            },
            after_data={
                "payment_id": payment.id,
                "fee_id": fee_db.id,
                "amount": payment.amount,
                "status": payment.status,
                "payment_mode": payment.payment_mode,
                "fee_status": fee_db.fee_status,
                "order_status": order_db.status,
                "gateway_provider": gateway_provider,
                "gateway_order_id": gateway_order_id,
                "gateway_payment_id": gateway_payment_id,
            },
            request_id=request_id,
        )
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


def record_failed_gateway_event(
    *,
    session: Session,
    school_id: int,
    fee_id: int,
    payment_order_id: int,
    webhook_event: WebhookEvent,
) -> bool:
    """Mark an unsettled order FAILED without downgrading already-PAID orders or SUCCESS payments."""
    fee_db = session.exec(
        select(FeeObligation).where(FeeObligation.id == fee_id).with_for_update()
    ).first()
    if not fee_db or fee_db.school_id != school_id or fee_db.id is None:
        raise HTTPException(404, detail="Fee record not found")

    order_db = session.exec(
        select(PaymentOrder).where(PaymentOrder.id == payment_order_id).with_for_update()
    ).first()
    if not order_db or order_db.school_id != school_id or order_db.fee_id != fee_db.id:
        raise HTTPException(404, detail="Payment order not found")

    prior_success = None
    if order_db.gateway_order_id:
        prior_success = session.exec(
            select(Payment).where(
                Payment.gateway_provider == order_db.gateway_provider,
                Payment.gateway_order_id == order_db.gateway_order_id,
                Payment.status == "SUCCESS",
            )
        ).first()

    late_failure = (
        order_db.status in {"PAID", "OVERPAYMENT_REFUND_NEEDED"}
        or prior_success is not None
    )
    if late_failure:
        webhook_event.status = "IGNORED_LATE_FAILURE"
    elif order_db.status in {"CREATED", "PENDING"}:
        order_db.status = "FAILED"
        session.add(order_db)

    _attach_webhook_event_if_missing(session, webhook_event)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
    return late_failure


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
