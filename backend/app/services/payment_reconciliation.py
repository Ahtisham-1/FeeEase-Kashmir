import logging
from datetime import datetime, timedelta, timezone

from app.adapters.payment_gateway import fetch_order_payments
from app.models.payment_order import PAYMENT_ORDER_TTL_MINUTES, PaymentOrder
from app.services.payment_settlement import settle_gateway_payment
from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, col, select

logger = logging.getLogger(__name__)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def reconcile_stuck_orders(
    session: Session,
    *,
    older_than_minutes: int = PAYMENT_ORDER_TTL_MINUTES,
    limit: int = 50,
    school_id: int | None = None,
    now: datetime | None = None,
) -> dict[str, int]:
    """Reconcile stale CREATED/PENDING orders against the gateway when webhooks were dropped."""
    current_time = now or datetime.now(timezone.utc)
    cutoff = current_time - timedelta(minutes=older_than_minutes)

    stmt = (
        select(PaymentOrder)
        .where(
            col(PaymentOrder.status).in_(["CREATED", "PENDING"]),
            col(PaymentOrder.created_at) <= cutoff,
            col(PaymentOrder.gateway_order_id).is_not(None),
        )
        .order_by(col(PaymentOrder.created_at))
        .limit(limit)
    )
    if school_id is not None:
        stmt = stmt.where(col(PaymentOrder.school_id) == school_id)

    stale_orders = session.exec(stmt).all()
    candidates = [
        (
            order.id,
            order.school_id,
            order.fee_id,
            order.gateway_provider,
            order.gateway_order_id,
            _as_utc(order.expires_at),
        )
        for order in stale_orders
        if order.id is not None and order.gateway_order_id is not None
    ]
    # Release any read transaction before calling external gateway HTTP APIs.
    session.rollback()

    summary = {"checked": 0, "settled": 0, "expired": 0, "errors": 0}
    for (
        order_id,
        order_school_id,
        fee_id,
        provider,
        gateway_order_id,
        expires_at,
    ) in candidates:
        summary["checked"] += 1
        try:
            snapshots = fetch_order_payments(provider, gateway_order_id)
        except HTTPException:
            summary["errors"] += 1
            continue

        captured = next(
            (
                s
                for s in snapshots
                if s.status == "captured" and s.gateway_order_id == gateway_order_id
            ),
            None,
        )
        if captured is not None:
            try:
                _, created_now = settle_gateway_payment(
                    session=session,
                    school_id=order_school_id,
                    fee_id=fee_id,
                    payment_order_id=order_id,
                    gateway_provider=provider,
                    gateway_order_id=gateway_order_id,
                    gateway_payment_id=captured.gateway_payment_id,
                    captured_amount=captured.amount_inr,
                    currency=captured.currency,
                    recorded_by_user_id=None,
                    # Reconciliation exists to recover captured payments on
                    # stale orders; unpaid ones are expired below.
                    allow_expired_order=True,
                )
                if created_now:
                    summary["settled"] += 1
            except HTTPException:
                session.rollback()
                summary["errors"] += 1
            except SQLAlchemyError:
                session.rollback()
                logger.exception(
                    "Database error settling payment order %s during reconciliation",
                    order_id,
                )
                summary["errors"] += 1
            continue

        if current_time >= expires_at:
            try:
                order_db = session.exec(
                    select(PaymentOrder)
                    .where(col(PaymentOrder.id) == order_id)
                    .with_for_update()
                ).first()
                if order_db is not None and order_db.status in {"CREATED", "PENDING"}:
                    order_db.status = "EXPIRED"
                    session.add(order_db)
                    session.commit()
                    summary["expired"] += 1
                else:
                    session.rollback()
            except SQLAlchemyError:
                session.rollback()
                logger.exception(
                    "Database error expiring payment order %s during reconciliation",
                    order_id,
                )
                summary["errors"] += 1

    return summary
