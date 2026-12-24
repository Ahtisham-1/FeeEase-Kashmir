from datetime import datetime, timezone
import json
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.adapters.payment_gateway import paise_to_inr, verify_webhook_signature
from app.database import SessionDep
from app.models.payment_order import PaymentOrder
from app.models.school import School
from app.models.webhook_event import WebhookEvent
from app.services.audit import extract_request_id
from app.services.payment_settlement import (
    record_failed_gateway_event,
    settle_gateway_payment,
)

MAX_WEBHOOK_BYTES = 1_048_576
WEBHOOK_REPLAY_WINDOW_SECONDS = 300
WEBHOOK_FUTURE_SKEW_SECONDS = 60

router = APIRouter(prefix="/api/webhooks", tags=["Webhooks"])


async def _read_bounded_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_WEBHOOK_BYTES:
                raise HTTPException(413, detail="Webhook payload too large")
        except ValueError:
            raise HTTPException(400, detail="Invalid Content-Length header")

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_WEBHOOK_BYTES:
            raise HTTPException(413, detail="Webhook payload too large")
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/{provider}/{school_id}")
async def receive_payment_webhook(
    provider: str,
    school_id: int,
    request: Request,
    session: SessionDep,
    x_razorpay_signature: Annotated[
        str | None, Header(alias="X-Razorpay-Signature", max_length=256)
    ] = None,
    x_razorpay_event_id: Annotated[
        str | None, Header(alias="X-Razorpay-Event-Id", max_length=128)
    ] = None,
):
    normalized_provider = provider.strip().lower()
    if normalized_provider != "razorpay":
        raise HTTPException(404, detail="Unsupported webhook provider")

    raw_body = await _read_bounded_body(request)

    school = session.get(School, school_id)
    if not school or not school.webhook_secret or not x_razorpay_signature:
        raise HTTPException(401, detail="Invalid webhook signature")

    if not verify_webhook_signature(
        raw_body, x_razorpay_signature.strip(), school.webhook_secret
    ):
        raise HTTPException(401, detail="Invalid webhook signature")

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(400, detail="Invalid webhook JSON payload")
    if not isinstance(payload, dict):
        raise HTTPException(400, detail="Invalid webhook payload structure")

    created_at = payload.get("created_at")
    if isinstance(created_at, bool) or not isinstance(created_at, (int, float)):
        raise HTTPException(401, detail="Missing or invalid webhook timestamp")
    now_ts = datetime.now(timezone.utc).timestamp()
    if (
        now_ts - created_at > WEBHOOK_REPLAY_WINDOW_SECONDS
        or created_at - now_ts > WEBHOOK_FUTURE_SKEW_SECONDS
    ):
        raise HTTPException(401, detail="Stale webhook timestamp")

    event_id = (x_razorpay_event_id or "").strip()
    if not event_id:
        raise HTTPException(400, detail="Missing X-Razorpay-Event-Id header")

    existing_event = session.exec(
        select(WebhookEvent).where(
            WebhookEvent.provider == normalized_provider,
            WebhookEvent.school_id == school_id,
            WebhookEvent.event_id == event_id,
        )
    ).first()
    if existing_event is not None:
        return {"status": "ok", "duplicate": True}

    event_type = payload.get("event")
    if not isinstance(event_type, str) or not event_type.strip():
        raise HTTPException(400, detail="Missing webhook event type")
    event_type = event_type.strip()

    if event_type not in {"payment.captured", "order.paid", "payment.failed"}:
        session.add(
            WebhookEvent(
                provider=normalized_provider,
                school_id=school_id,
                event_id=event_id,
                event_type=event_type,
                status="IGNORED",
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return {"status": "ok", "duplicate": True}
        return {"status": "ok", "ignored": True}

    payload_data = payload.get("payload")
    payment_data = (
        payload_data.get("payment") if isinstance(payload_data, dict) else None
    )
    payment_entity = (
        payment_data.get("entity") if isinstance(payment_data, dict) else None
    )
    if not isinstance(payment_entity, dict):
        raise HTTPException(400, detail="Invalid webhook payment entity")

    gateway_order_id = payment_entity.get("order_id")
    if not isinstance(gateway_order_id, str) or not gateway_order_id.strip():
        raise HTTPException(400, detail="Incomplete webhook payment payload")
    gateway_order_id = gateway_order_id.strip()

    order = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.gateway_provider == normalized_provider,
            PaymentOrder.gateway_order_id == gateway_order_id,
        )
    ).first()
    if not order or order.school_id != school_id or order.id is None:
        raise HTTPException(404, detail="Payment order not found")

    if event_type == "payment.failed":
        ignored_late_failure = record_failed_gateway_event(
            session=session,
            school_id=school_id,
            fee_id=order.fee_id,
            payment_order_id=order.id,
            webhook_event=WebhookEvent(
                provider=normalized_provider,
                school_id=school_id,
                event_id=event_id,
                event_type=event_type,
                status="PROCESSED",
            ),
        )
        return {
            "status": "ok",
            "ignored_late_failure": ignored_late_failure,
        }

    gateway_payment_id = payment_entity.get("id")
    amount_paise = payment_entity.get("amount")
    currency = payment_entity.get("currency")
    entity_status = payment_entity.get("status")
    if (
        not isinstance(gateway_payment_id, str)
        or not gateway_payment_id.strip()
        or not isinstance(currency, str)
        or not currency.strip()
    ):
        raise HTTPException(400, detail="Incomplete webhook payment payload")
    if entity_status is not None and str(entity_status).lower() != "captured":
        raise HTTPException(400, detail="Webhook payment is not captured")

    captured_amount = paise_to_inr(amount_paise)
    webhook_event = WebhookEvent(
        provider=normalized_provider,
        school_id=school_id,
        event_id=event_id,
        event_type=event_type,
        status="PROCESSED",
    )
    payment, created_now = settle_gateway_payment(
        session=session,
        school_id=school_id,
        fee_id=order.fee_id,
        payment_order_id=order.id,
        gateway_provider=normalized_provider,
        gateway_order_id=gateway_order_id,
        gateway_payment_id=gateway_payment_id.strip(),
        captured_amount=captured_amount,
        currency=currency.strip().upper(),
        recorded_by_user_id=None,
        webhook_event=webhook_event,
        request_id=extract_request_id(request),
        # A captured webhook payment is real money: record it (or flag
        # overpayment for refund) even if our internal order TTL passed.
        allow_expired_order=True,
    )
    return {
        "status": "ok",
        "payment_id": payment.id,
        "payment_status": payment.status,
        "duplicate": not created_now,
    }
