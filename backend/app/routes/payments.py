import hashlib
import os
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from app.adapters.payment_gateway import (
    create_order,
    fetch_gateway_payment,
    get_razorpay_credentials,
    verify_checkout_signature,
)
from app.database import SessionDep
from app.models.fee import FeeObligation
from app.models.pagination import PaginatedResponse, escape_ilike_literal, paginate_query
from app.models.payment import (
    Payment,
    PaymentCreate,
    PaymentResponse,
    PaymentReverseCreate,
)
from app.models.payment_idempotency import IDEMPOTENCY_TTL_HOURS, PaymentIdempotency
from app.models.payment_order import (
    PAYMENT_ORDER_TTL_MINUTES,
    PaymentOrder,
    PaymentOrderCreate,
    PaymentOrderResponse,
    PaymentOrderVerifyCreate,
)
from app.models.student import StudentBlueprint
from app.models.user import User
from app.rate_limiter import (
    PAYMENT_IP_LIMIT,
    PAYMENT_USER_LIMIT,
    check_rate_limit,
    get_client_ip,
)
from app.security import (
    CurrentUser,
    get_authorized_student,
    get_current_user,
    require_admin,
    require_non_empty_text,
    require_student_access,
)
from app.services.audit import extract_request_id, record_audit_log
from app.services.fee_state import compute_fee_status
from app.services.payment_reconciliation import reconcile_stuck_orders
from app.services.payment_settlement import settle_gateway_payment

router = APIRouter(
    prefix="/api/payments", tags=["Payments"], dependencies=[Depends(get_current_user)]
)


def allow_simulated_payments() -> bool:
    """Return True only when simulated checkout is enabled (defaults False in production)."""
    raw_flag = os.getenv("ALLOW_SIMULATED_PAYMENTS")
    if raw_flag is not None and raw_flag.strip() != "":
        return raw_flag.strip().lower() in {"1", "true", "yes", "on"}
    env_name = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "").strip().lower()
    return env_name != "production"


def _compute_payment_request_hash(fee_id: int, amount: int) -> str:
    return hashlib.sha256(f"{fee_id}:{amount}".encode("utf-8")).hexdigest()


def _resolve_existing_idempotency_payment(
    session: SessionDep,
    school_id: int,
    user_id: int,
    idempotency_key: str,
    fee_id: int,
    amount: int,
    request_hash: str,
) -> Payment | None:
    """Return a prior replayed Payment for an active key or raise 409 on payload mismatch."""
    existing_idem = session.exec(
        select(PaymentIdempotency).where(
            PaymentIdempotency.school_id == school_id,
            PaymentIdempotency.user_id == user_id,
            PaymentIdempotency.idempotency_key == idempotency_key,
        )
    ).first()
    if existing_idem is None:
        return None
    expires_at = existing_idem.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) >= expires_at:
        session.delete(existing_idem)
        session.flush()
        return None
    if (
        existing_idem.request_hash != request_hash
        or existing_idem.fee_id != fee_id
        or existing_idem.amount != amount
    ):
        raise HTTPException(
            409,
            detail="Idempotency key already used with different payment details",
        )
    return session.get(Payment, existing_idem.payment_id)


def _enforce_payment_rate_limit(user_id: int, request: Request) -> None:
    client_ip = get_client_ip(request)
    if check_rate_limit(
        f"payment-user:{user_id}", limit=PAYMENT_USER_LIMIT
    ) or check_rate_limit(f"payment-ip:{client_ip}", limit=PAYMENT_IP_LIMIT):
        raise HTTPException(
            status_code=429,
            detail="Too many payment requests. Please try again later.",
        )


def _load_locked_fee_and_student(
    fee_id: int, current_user: User, session: SessionDep
) -> tuple[FeeObligation, StudentBlueprint]:
    payment_db = session.exec(
        select(FeeObligation)
        .where(FeeObligation.id == fee_id)
        .with_for_update()
    ).first()
    if not payment_db:
        raise HTTPException(status_code=404, detail="Fee record not found")

    student = session.get(StudentBlueprint, payment_db.student_id)
    if (
        not student
        or payment_db.school_id != current_user.school_id
        or student.school_id != current_user.school_id
    ):
        raise HTTPException(status_code=404, detail="Fee record not found")
    require_student_access(student, current_user)
    if payment_db.id is None:
        raise HTTPException(500, detail="Fee record has no database ID")
    return payment_db, student


def _compute_already_paid(session: SessionDep, fee_id: int) -> int:
    existing_payments = session.exec(
        select(Payment).where(
            Payment.fee_id == fee_id,
            Payment.status == "SUCCESS",
        )
    ).all()
    return sum(p.amount for p in existing_payments)


# Payment Endpoints
@router.post("/orders", response_model=PaymentOrderResponse)
def create_payment_order(
    payload: PaymentOrderCreate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    if current_user.id is None:
        raise HTTPException(500, detail="Authenticated user has no database ID")
    _enforce_payment_rate_limit(current_user.id, request)

    fee_db, _student = _load_locked_fee_and_student(
        payload.fee_id, current_user, session
    )
    if fee_db.id is None:
        raise HTTPException(500, detail="Fee record has no database ID")
    if fee_db.fee_status == "paid":
        raise HTTPException(status_code=409, detail="Fee has already paid")
    if fee_db.fee_status == "cancelled":
        raise HTTPException(status_code=409, detail="Cannot pay a cancelled fee")

    already_paid = _compute_already_paid(session, fee_db.id)
    remaining_due = fee_db.fee_amount - already_paid
    if remaining_due <= 0:
        raise HTTPException(status_code=409, detail="Fee has already paid")

    order_amount = payload.amount if payload.amount is not None else remaining_due
    if order_amount > remaining_due:
        raise HTTPException(
            400,
            detail=f"payment of {order_amount} exceeds remaining balance of {remaining_due}",
        )

    now = datetime.now(timezone.utc)
    active_orders = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.fee_id == fee_db.id,
            col(PaymentOrder.status).in_(["CREATED", "PENDING"]),
        )
    ).all()
    for active_order in active_orders:
        expires_at = active_order.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if now >= expires_at:
            active_order.status = "EXPIRED"
            session.add(active_order)
            session.flush()
            continue
        if (
            active_order.user_id == current_user.id
            and active_order.expected_amount == order_amount
            and active_order.gateway_provider == payload.gateway_provider
        ):
            session.commit()
            session.refresh(active_order)
            return active_order
        raise HTTPException(
            status_code=409,
            detail="An active payment order already exists for this fee",
        )

    fee_id = fee_db.id
    school_id = fee_db.school_id
    user_id = current_user.id

    # Commit the validation transaction (including any EXPIRED transitions
    # above) to release the fee row lock before the external gateway call,
    # mirroring verify_payment_order. No PaymentOrder has been added yet,
    # so a gateway failure/timeout creates no order or payment writes.
    session.commit()
    gateway_order_id = create_order(
        amount_paise=order_amount * 100,
        receipt=f"feeease_fee_{fee_id}",
        notes={"fee_id": str(fee_id), "school_id": str(school_id)},
    )

    order = PaymentOrder(
        school_id=school_id,
        fee_id=fee_id,
        user_id=user_id,
        expected_amount=order_amount,
        currency="INR",
        gateway_provider=payload.gateway_provider,
        gateway_order_id=gateway_order_id,
        status="CREATED",
        created_at=now,
        expires_at=now + timedelta(minutes=PAYMENT_ORDER_TTL_MINUTES),
    )
    session.add(order)
    try:
        session.commit()
        session.refresh(order)
        return order
    except IntegrityError:
        session.rollback()
        # A concurrent request may have committed the active order while
        # this request was calling the gateway; return it if it matches.
        existing_order = session.exec(
            select(PaymentOrder).where(
                PaymentOrder.fee_id == fee_id,
                col(PaymentOrder.status).in_(["CREATED", "PENDING"]),
            )
        ).first()
        if (
            existing_order is not None
            and existing_order.user_id == user_id
            and existing_order.expected_amount == order_amount
            and existing_order.gateway_provider == payload.gateway_provider
        ):
            return existing_order
        raise HTTPException(
            status_code=409,
            detail="An active payment order already exists for this fee",
        )
    except Exception:
        session.rollback()
        raise HTTPException(500, detail="Failed to create payment order")


@router.post("/orders/{order_id}/verify", response_model=PaymentResponse)
def verify_payment_order(
    order_id: int,
    payload: PaymentOrderVerifyCreate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    if current_user.id is None:
        raise HTTPException(500, detail="Authenticated user has no database ID")
    _enforce_payment_rate_limit(current_user.id, request)

    order = session.get(PaymentOrder, order_id)
    if not order or order.school_id != current_user.school_id:
        raise HTTPException(404, detail="Payment order not found")
    fee_db = session.get(FeeObligation, order.fee_id)
    student = session.get(StudentBlueprint, fee_db.student_id) if fee_db else None
    if (
        not fee_db
        or not student
        or fee_db.school_id != current_user.school_id
        or student.school_id != current_user.school_id
    ):
        raise HTTPException(404, detail="Payment order not found")
    require_student_access(student, current_user)
    if not order.gateway_order_id or order.id is None or fee_db.id is None:
        raise HTTPException(400, detail="Payment order has no gateway order ID")

    order_expires_at = order.expires_at
    if order_expires_at.tzinfo is None:
        order_expires_at = order_expires_at.replace(tzinfo=timezone.utc)
    if order.status == "EXPIRED" or datetime.now(timezone.utc) >= order_expires_at:
        if order.status in {"CREATED", "PENDING"}:
            order.status = "EXPIRED"
            session.add(order)
            session.commit()
        raise HTTPException(409, detail="Payment order has expired")

    if payload.gateway_signature is not None:
        _, key_secret = get_razorpay_credentials()
        if not verify_checkout_signature(
            order.gateway_order_id,
            payload.gateway_payment_id.strip(),
            payload.gateway_signature.strip(),
            key_secret,
        ):
            raise HTTPException(401, detail="Invalid payment signature")

    school_id = order.school_id
    fee_id = fee_db.id
    payment_order_id = order.id
    gateway_provider = order.gateway_provider
    gateway_order_id = order.gateway_order_id
    gateway_payment_id = payload.gateway_payment_id.strip()
    if not gateway_payment_id:
        raise HTTPException(400, detail="gateway_payment_id cannot be empty")

    # Release the read snapshot before making an external gateway network call.
    session.rollback()

    snapshot = fetch_gateway_payment(gateway_provider, gateway_payment_id)
    if snapshot.status != "captured":
        raise HTTPException(400, detail="Gateway payment is not captured")
    if snapshot.gateway_order_id != gateway_order_id:
        raise HTTPException(400, detail="Gateway payment does not match this order")

    payment, _ = settle_gateway_payment(
        session=session,
        school_id=school_id,
        fee_id=fee_id,
        payment_order_id=payment_order_id,
        gateway_provider=gateway_provider,
        gateway_order_id=gateway_order_id,
        gateway_payment_id=snapshot.gateway_payment_id,
        captured_amount=snapshot.amount_inr,
        currency=snapshot.currency,
        recorded_by_user_id=current_user.id,
        request_id=extract_request_id(request),
    )
    return payment


@router.post("/orders/reconcile", dependencies=[Depends(require_admin)])
def reconcile_school_orders(
    session: SessionDep,
    current_user: CurrentUser,
    older_than_minutes: int = Query(default=2, ge=1, le=1440),
):
    """Settle or expire stuck orders for the admin's school when both client verify and webhook failed."""
    if current_user.school_id is None:
        raise HTTPException(status_code=403, detail="Admin is not assigned to a school")
    return reconcile_stuck_orders(
        session,
        older_than_minutes=older_than_minutes,
        school_id=current_user.school_id,
    )


@router.post("/", response_model=PaymentResponse)
def assign_payments(
    payload: PaymentCreate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", max_length=128)
    ] = None,
):
    if current_user.id is None:
        raise HTTPException(500, detail="Authenticated user has no database ID")

    if current_user.role == "parent" and not allow_simulated_payments():
        raise HTTPException(
            status_code=403,
            detail="Simulated payments are disabled",
        )

    _enforce_payment_rate_limit(current_user.id, request)

    if idempotency_key is None:
        raise HTTPException(400, detail="Idempotency-Key header is required")
    cleaned_idempotency_key = idempotency_key.strip()
    if not cleaned_idempotency_key:
        raise HTTPException(400, detail="Idempotency-Key cannot be empty")
    if len(cleaned_idempotency_key) < 8:
        raise HTTPException(
            400, detail="Idempotency-Key must be at least 8 characters"
        )

    request_hash = _compute_payment_request_hash(payload.fee_id, payload.amount)
    if current_user.school_id is not None:
        replayed_payment = _resolve_existing_idempotency_payment(
            session=session,
            school_id=current_user.school_id,
            user_id=current_user.id,
            idempotency_key=cleaned_idempotency_key,
            fee_id=payload.fee_id,
            amount=payload.amount,
            request_hash=request_hash,
        )
        if replayed_payment is not None:
            return replayed_payment

    payment_db, student = _load_locked_fee_and_student(
        payload.fee_id, current_user, session
    )
    if payment_db.id is None:
        raise HTTPException(500, detail="Fee record has no database ID")

    replayed_payment = _resolve_existing_idempotency_payment(
        session=session,
        school_id=payment_db.school_id,
        user_id=current_user.id,
        idempotency_key=cleaned_idempotency_key,
        fee_id=payment_db.id,
        amount=payload.amount,
        request_hash=request_hash,
    )
    if replayed_payment is not None:
        return replayed_payment

    if payment_db.fee_status == "paid":
        raise HTTPException(status_code=409, detail="Fee has already paid")
    if payment_db.fee_status == "cancelled":
        raise HTTPException(status_code=409, detail="Cannot pay a cancelled fee")

    if payload.amount <= 0:
        raise HTTPException(400, detail="The payment amount cannot be zero")
    already_paid = _compute_already_paid(session, payload.fee_id)
    remaining_due = payment_db.fee_amount - already_paid
    if payload.amount > remaining_due:
        raise HTTPException(
            400,
            detail=f"payment of {payload.amount} exceeds remaining balance of {remaining_due}",
        )
    prior_fee_status = payment_db.fee_status
    payment_db.fee_status = compute_fee_status(
        already_paid + payload.amount, payment_db.fee_amount
    )
    if student.id is None:
        raise HTTPException(500, detail="Student record has no database ID")
    paid_now = datetime.now(timezone.utc)
    payment_mode = "manual_cash_bank" if current_user.role == "admin" else "simulated"
    payment = Payment(
        amount=payload.amount,
        date_time=paid_now.isoformat(),
        paid_at=paid_now,
        fee_id=payment_db.id,
        student_id=student.id,
        school_id=payment_db.school_id,
        status="SUCCESS",
        payment_mode=payment_mode,
        recorded_by_user_id=current_user.id,
    )
    session.add(payment_db)
    session.add(payment)
    try:
        session.flush()
        if payment.id is None or payment_db.id is None:
            raise RuntimeError("Missing persisted IDs for idempotency record")
        session.add(
            PaymentIdempotency(
                school_id=payment_db.school_id,
                user_id=current_user.id,
                idempotency_key=cleaned_idempotency_key,
                fee_id=payment_db.id,
                amount=payload.amount,
                request_hash=request_hash,
                payment_id=payment.id,
                expires_at=paid_now + timedelta(hours=IDEMPOTENCY_TTL_HOURS),
            )
        )
        record_audit_log(
            session,
            school_id=payment_db.school_id,
            actor_user_id=current_user.id,
            action="payment.created",
            entity_type="payment",
            entity_id=payment.id,
            before_data={"fee_status": prior_fee_status},
            after_data={
                "payment_id": payment.id,
                "fee_id": payment_db.id,
                "amount": payment.amount,
                "status": payment.status,
                "payment_mode": payment.payment_mode,
                "fee_status": payment_db.fee_status,
            },
            request_id=extract_request_id(request),
        )
        session.commit()
        session.refresh(payment)
        return payment
    except IntegrityError:
        session.rollback()
        if payment_db.id is not None:
            replayed_payment = _resolve_existing_idempotency_payment(
                session=session,
                school_id=payment_db.school_id,
                user_id=current_user.id,
                idempotency_key=cleaned_idempotency_key,
                fee_id=payment_db.id,
                amount=payload.amount,
                request_hash=request_hash,
            )
            if replayed_payment is not None:
                return replayed_payment
        raise HTTPException(500, detail="Failed to pay fees due to database errors")
    except Exception:
        session.rollback()
        raise HTTPException(500, detail="Failed to pay fees due to database errors")


@router.post(
    "/{payment_id}/reverse",
    response_model=PaymentResponse,
    dependencies=[Depends(require_admin)],
)
def reverse_payment(
    payment_id: int,
    payload: PaymentReverseCreate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    if current_user.id is None or current_user.school_id is None:
        raise HTTPException(403, detail="Admin is not assigned to a school")
    reason = require_non_empty_text(payload.reason, "Reversal reason")

    target_payment = session.get(Payment, payment_id)
    if not target_payment or target_payment.school_id != current_user.school_id:
        raise HTTPException(404, detail="Payment record not found")

    # Lock top-down (FeeObligation -> PaymentOrder -> Payment) to match settlement order.
    fee_db = session.exec(
        select(FeeObligation)
        .where(FeeObligation.id == target_payment.fee_id)
        .with_for_update()
    ).first()
    if not fee_db or fee_db.school_id != current_user.school_id or fee_db.id is None:
        raise HTTPException(404, detail="Fee record not found")

    order_db = None
    if target_payment.gateway_provider and target_payment.gateway_order_id:
        order_db = session.exec(
            select(PaymentOrder)
            .where(
                PaymentOrder.gateway_provider == target_payment.gateway_provider,
                PaymentOrder.gateway_order_id == target_payment.gateway_order_id,
            )
            .with_for_update()
        ).first()

    payment_db = session.exec(
        select(Payment).where(Payment.id == payment_id).with_for_update()
    ).first()
    if (
        not payment_db
        or payment_db.school_id != current_user.school_id
        or payment_db.id is None
    ):
        raise HTTPException(404, detail="Payment record not found")

    if payment_db.status in {"REVERSED", "REFUNDED"}:
        raise HTTPException(409, detail="Payment has already been reversed")
    if payment_db.status not in {"SUCCESS", "OVERPAYMENT_REFUND_NEEDED"}:
        raise HTTPException(409, detail="Only settled payments can be reversed")

    prior_payment_status = payment_db.status
    prior_fee_status = fee_db.fee_status
    payment_db.status = payload.status
    session.add(payment_db)
    session.flush()

    if order_db is not None and order_db.status in {
        "PAID",
        "OVERPAYMENT_REFUND_NEEDED",
    }:
        order_db.status = payload.status
        session.add(order_db)

    if fee_db.fee_status != "cancelled":
        remaining_paid = _compute_already_paid(session, fee_db.id)
        fee_db.fee_status = compute_fee_status(remaining_paid, fee_db.fee_amount)
        session.add(fee_db)

    record_audit_log(
        session,
        school_id=payment_db.school_id,
        actor_user_id=current_user.id,
        action="payment.reversed",
        entity_type="payment",
        entity_id=payment_db.id,
        before_data={
            "status": prior_payment_status,
            "fee_status": prior_fee_status,
        },
        after_data={
            "status": payment_db.status,
            "fee_status": fee_db.fee_status,
            "amount": payment_db.amount,
            "reason": reason,
        },
        request_id=extract_request_id(request),
    )
    session.commit()
    session.refresh(payment_db)
    return payment_db


@router.get("/", response_model=PaginatedResponse[PaymentResponse])
def read_all_payments(
    session: SessionDep,
    current_user: CurrentUser,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    status: str | None = Query(default=None),
):
    if current_user.role == "admin":
        if current_user.school_id is None:
            return PaginatedResponse(total=0, page=page, limit=limit, data=[])
        statement = select(Payment).where(Payment.school_id == current_user.school_id)
    elif current_user.role == "parent":
        if not current_user.parent_id or current_user.school_id is None:
            return PaginatedResponse(total=0, page=page, limit=limit, data=[])
        statement = (
            select(Payment)
            .join(StudentBlueprint)
            .where(
                Payment.school_id == current_user.school_id,
                StudentBlueprint.school_id == current_user.school_id,
                StudentBlueprint.parent_id == current_user.parent_id,
            )
        )
    else:
        return PaginatedResponse(total=0, page=page, limit=limit, data=[])

    if status and status.strip():
        statement = statement.where(
            col(Payment.status).ilike(escape_ilike_literal(status.strip()), escape="\\")
        )
    statement = statement.order_by(col(Payment.id))
    return paginate_query(session, statement, page, limit)


@router.get("/student/{student_id}", response_model=list[PaymentResponse])
def read_student_payments(
    student_id: int, session: SessionDep, current_user: CurrentUser
):
    get_authorized_student(student_id, session, current_user)
    payments = session.exec(
        select(Payment).where(
            Payment.student_id == student_id,
            Payment.school_id == current_user.school_id,
        )
    ).all()
    return payments
