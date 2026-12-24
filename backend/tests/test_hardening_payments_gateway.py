"""Hardening tests for payment gateway deep edges (standalone helpers).

Targets money-critical edges not covered in test_payment_security.py:
create_order response validation variants, gateway HTTP mapping, webhook
size/signature boundaries, cross-school event replay, verify status /
fractional-paise / currency rejection, sequential double-verify, order
expiry boundary, concurrent idempotency mismatch, and reversal of
REFUNDED/unsettled payments.
"""

import hashlib
import hmac
import json
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete, select

from app.adapters.payment_gateway import GatewayPaymentSnapshot
from app.database import create_db_and_tables, engine
from app.main import app
from app.models.audit_log import AuditLog
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_idempotency import PaymentIdempotency
from app.models.payment_order import PaymentOrder
from app.models.rate_limit import RateLimitEvent
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.models.webhook_event import WebhookEvent
from app.security import create_access_token, hash_password


@pytest.fixture(autouse=True)
def _h_reset_payment_rate_limit():
    with Session(engine) as session:
        session.exec(
            delete(RateLimitEvent).where(
                col(RateLimitEvent.ip_address) == "payment-ip:testclient"
            )
        )
        session.commit()
    yield
    with Session(engine) as session:
        session.exec(
            delete(RateLimitEvent).where(
                col(RateLimitEvent.ip_address) == "payment-ip:testclient"
            )
        )
        session.commit()


def _h_setup_parent_with_fee(fee_amount: int = 1000):
    create_db_and_tables()
    suffix = uuid4().hex[:8]
    with Session(engine) as session:
        school = School(name=f"Hardening School {suffix}")
        session.add(school)
        session.flush()
        assert school.id is not None
        parent = ParentBlueprint(
            name="Hard Parent",
            phone=f"+9198{int(suffix, 16) % 10**8:08d}",
            school_id=school.id,
        )
        session.add(parent)
        session.flush()
        assert parent.id is not None
        user = User(
            email=f"hard-parent-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="parent",
            parent_id=parent.id,
            school_id=school.id,
        )
        student = StudentBlueprint(
            student_name="Hard Student",
            phone=parent.phone,
            grade="Class 4",
            tuition_fee=fee_amount,
            parent_id=parent.id,
            school_id=school.id,
        )
        session.add(user)
        session.add(student)
        session.flush()
        assert user.id is not None and student.id is not None
        fee = FeeObligation(
            student_id=student.id,
            school_id=school.id,
            fee_amount=fee_amount,
            month="January",
            academic_year=2026,
            fee_type="tuition",
            fee_status="pending",
        )
        session.add(fee)
        session.commit()
        session.refresh(fee)
        assert fee.id is not None
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': user.email, 'role': 'parent'})}"
        }
        return {
            "school_id": school.id,
            "parent_id": parent.id,
            "user_id": user.id,
            "student_id": student.id,
            "fee_id": fee.id,
            "headers": headers,
        }


def _h_cleanup(ctx: dict) -> None:
    with Session(engine) as session:
        for model in (AuditLog, WebhookEvent, PaymentIdempotency, PaymentOrder, Payment):
            for row in session.exec(
                select(model).where(model.school_id == ctx["school_id"])  # type: ignore[attr-defined]
            ).all():
                session.delete(row)
            session.flush()
        for row in session.exec(
            select(FeeObligation).where(FeeObligation.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(StudentBlueprint).where(StudentBlueprint.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        for row in session.exec(
            select(User).where(User.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(ParentBlueprint).where(ParentBlueprint.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        school = session.get(School, ctx["school_id"])
        if school is not None:
            session.delete(school)
        session.commit()


def _h_stub_create_order(monkeypatch):
    def fake_create_order(amount_paise, receipt=None, notes=None):
        assert isinstance(amount_paise, int) and not isinstance(amount_paise, bool)
        assert amount_paise > 0
        return f"order_fake_{uuid4().hex[:16]}"

    monkeypatch.setattr("app.routes.payments.create_order", fake_create_order)


def _h_sign(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _h_admin_headers(ctx: dict, label: str) -> dict:
    suffix = uuid4().hex[:8]
    with Session(engine) as session:
        admin = User(
            email=f"hard-{label}-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="admin",
            school_id=ctx["school_id"],
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
        return {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
        }


def _h_set_webhook_secret(ctx: dict, secret: str) -> None:
    with Session(engine) as session:
        school = session.get(School, ctx["school_id"])
        assert school is not None
        school.webhook_secret = secret
        session.add(school)
        session.commit()


def _h_no_payment_state(ctx: dict):
    with Session(engine) as session:
        payments = session.exec(
            select(Payment).where(Payment.school_id == ctx["school_id"])
        ).all()
        fee = session.get(FeeObligation, ctx["fee_id"])
        assert payments == []
        assert fee is not None and fee.fee_status == "pending"


def _h_create_order(client, ctx: dict) -> dict:
    res = client.post(
        "/api/payments/orders", headers=ctx["headers"], json={"fee_id": ctx["fee_id"]}
    )
    assert res.status_code == 200, res.text
    return res.json()


class _HFakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self._payload).encode("utf-8")


def test_hardening_create_order_rejects_bad_gateway_response_variants(monkeypatch):
    """currency!=INR, status!=created, bad/missing amount, bad id -> 502, no DB row."""
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    state: dict = {}

    def fake_urlopen(req, timeout=None):
        return _HFakeResponse(state["payload"])

    base = {
        "id": f"order_bad_{uuid4().hex[:12]}",
        "amount": 100000,
        "currency": "INR",
        "status": "created",
    }
    variants = {
        "currency_usd": {**base, "currency": "USD"},
        "status_attempted": {**base, "status": "attempted"},
        "amount_bool": {**base, "amount": True},
        "amount_float": {**base, "amount": 100000.0},
        "amount_missing": {k: v for k, v in base.items() if k != "amount"},
        "id_missing": {k: v for k, v in base.items() if k != "id"},
        "id_bad_prefix": {**base, "id": f"pay_{uuid4().hex[:12]}"},
    }
    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen", fake_urlopen
        )
        with TestClient(app) as client:
            for name, payload in variants.items():
                state["payload"] = payload
                res = client.post(
                    "/api/payments/orders",
                    headers=ctx["headers"],
                    json={"fee_id": ctx["fee_id"]},
                )
                assert res.status_code == 502, f"{name}: {res.status_code} {res.text}"
        with Session(engine) as session:
            assert (
                session.exec(
                    select(PaymentOrder).where(
                        PaymentOrder.school_id == ctx["school_id"]
                    )
                ).all()
                == []
            )
            fee = session.get(FeeObligation, ctx["fee_id"])
            assert fee is not None and fee.fee_status == "pending"
    finally:
        _h_cleanup(ctx)


def test_hardening_create_order_gateway_403_is_503_and_400_is_502_no_db_row(monkeypatch):
    """_razorpay_post maps 401/403->503; other HTTP errors (400)->502. Neither writes rows."""
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    state = {"code": 403}

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url, state["code"], "boom", hdrs=None, fp=None
        )

    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen", fake_urlopen
        )
        with TestClient(app) as client:
            for code, expected in ((403, 503), (400, 502)):
                state["code"] = code
                res = client.post(
                    "/api/payments/orders",
                    headers=ctx["headers"],
                    json={"fee_id": ctx["fee_id"]},
                )
                assert res.status_code == expected, f"gateway {code}: {res.status_code}"
        with Session(engine) as session:
            assert (
                session.exec(
                    select(PaymentOrder).where(
                        PaymentOrder.school_id == ctx["school_id"]
                    )
                ).all()
                == []
            )
    finally:
        _h_cleanup(ctx)


def test_hardening_webhook_size_boundary_and_empty_or_missing_signature():
    """Code boundary is MAX_WEBHOOK_BYTES=1_048_576 (not 1_000_000): at/under -> sig check (401
    with bad sig); one byte over -> 413. Empty/missing signature -> 401."""
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    _h_set_webhook_secret(ctx, f"whsec_hard_{uuid4().hex[:8]}")
    url = f"/api/webhooks/razorpay/{ctx['school_id']}"
    try:
        with TestClient(app) as client:
            for size in (1_000_000, 1_000_001, 1_048_576):
                res = client.post(
                    url,
                    content=b"x" * size,
                    headers={
                        "X-Razorpay-Signature": "bad_sig",
                        "X-Razorpay-Event-Id": f"evt_size_{size}",
                    },
                )
                assert res.status_code == 401, f"size {size}: {res.status_code}"
            over = client.post(
                url,
                content=b"x" * 1_048_577,
                headers={
                    "X-Razorpay-Signature": "bad_sig",
                    "X-Razorpay-Event-Id": "evt_size_over",
                },
            )
            assert over.status_code == 413

            body = b'{"event":"payment.captured"}'
            missing = client.post(url, content=body, headers={"X-Razorpay-Event-Id": "evt_nosig"})
            assert missing.status_code == 401
            empty = client.post(
                url,
                content=body,
                headers={"X-Razorpay-Signature": "", "X-Razorpay-Event-Id": "evt_emptysig"},
            )
            assert empty.status_code == 401
    finally:
        _h_cleanup(ctx)


def test_hardening_webhook_cross_school_replay_and_wrong_secret_never_settle_other_school(
    monkeypatch,
):
    """After A settles, replaying A's event_id/body to B (valid B sig) -> 404, B untouched;
    A-secret signature to B -> 401."""
    _h_stub_create_order(monkeypatch)
    ctx_a = _h_setup_parent_with_fee(fee_amount=1000)
    ctx_b = _h_setup_parent_with_fee(fee_amount=1000)
    secret_a = f"whsec_ha_{uuid4().hex[:8]}"
    secret_b = f"whsec_hb_{uuid4().hex[:8]}"
    try:
        _h_set_webhook_secret(ctx_a, secret_a)
        _h_set_webhook_secret(ctx_b, secret_b)
        with TestClient(app) as client:
            order_a = _h_create_order(client, ctx_a)
            order_b = _h_create_order(client, ctx_b)
            body = json.dumps(
                {
                    "event": "payment.captured",
                    "created_at": int(datetime.now(timezone.utc).timestamp()),
                    "payload": {
                        "payment": {
                            "entity": {
                                "id": f"pay_{uuid4().hex[:12]}",
                                "order_id": order_a["gateway_order_id"],
                                "amount": 100000,
                                "currency": "INR",
                                "status": "captured",
                            }
                        }
                    },
                }
            ).encode("utf-8")
            event_id = f"evt_{uuid4().hex[:12]}"
            ok = client.post(
                f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                content=body,
                headers={
                    "X-Razorpay-Signature": _h_sign(body, secret_a),
                    "X-Razorpay-Event-Id": event_id,
                },
            )
            assert ok.status_code == 200 and ok.json()["duplicate"] is False

            # Same event_id replayed to OTHER school, correctly re-signed with B's secret.
            replay_b = client.post(
                f"/api/webhooks/razorpay/{ctx_b['school_id']}",
                content=body,
                headers={
                    "X-Razorpay-Signature": _h_sign(body, secret_b),
                    "X-Razorpay-Event-Id": event_id,
                },
            )
            assert replay_b.status_code == 404
            # A's secret against B's endpoint.
            assert (
                client.post(
                    f"/api/webhooks/razorpay/{ctx_b['school_id']}",
                    content=body,
                    headers={
                        "X-Razorpay-Signature": _h_sign(body, secret_a),
                        "X-Razorpay-Event-Id": f"evt_{uuid4().hex[:8]}",
                    },
                ).status_code
                == 401
            )

        with Session(engine) as session:
            a_payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx_a["fee_id"])
            ).all()
            b_payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx_b["fee_id"])
            ).all()
            b_order = session.get(PaymentOrder, order_b["id"])
            b_fee = session.get(FeeObligation, ctx_b["fee_id"])
            assert len(a_payments) == 1
            assert b_payments == []
            assert b_order is not None and b_order.status == "CREATED"
            assert b_fee is not None and b_fee.fee_status == "pending"
    finally:
        _h_cleanup(ctx_a)
        _h_cleanup(ctx_b)


def test_hardening_verify_rejects_failed_and_authorized_gateway_status(monkeypatch):
    """Only 'captured' settles; failed/authorized -> 400, no payment, order stays CREATED."""
    _h_stub_create_order(monkeypatch)
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    state = {"status": "failed"}
    try:
        with TestClient(app) as client:
            order = _h_create_order(client, ctx)
            gw_payment_id = f"pay_{uuid4().hex[:12]}"

            def fake_fetch(provider, payment_id):
                return GatewayPaymentSnapshot(
                    gateway_provider=provider,
                    gateway_order_id=order["gateway_order_id"],
                    gateway_payment_id=payment_id,
                    amount_inr=1000,
                    currency="INR",
                    status=state["status"],
                )

            monkeypatch.setattr("app.routes.payments.fetch_gateway_payment", fake_fetch)
            for status in ("failed", "authorized"):
                state["status"] = status
                res = client.post(
                    f"/api/payments/orders/{order['id']}/verify",
                    headers=ctx["headers"],
                    json={"gateway_payment_id": gw_payment_id},
                )
                assert res.status_code == 400, f"{status}: {res.status_code} {res.text}"
        with Session(engine) as session:
            saved = session.get(PaymentOrder, order["id"])
            assert saved is not None and saved.status == "CREATED"
        _h_no_payment_state(ctx)
    finally:
        _h_cleanup(ctx)


def test_hardening_verify_rejects_fractional_paise_via_real_gateway_parse(monkeypatch):
    """Real fetch+paise_to_inr: 100050 paise (fractional rupee) -> 400, no partial state."""
    _h_stub_create_order(monkeypatch)
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            order = _h_create_order(client, ctx)
            gw_payment_id = f"pay_{uuid4().hex[:12]}"

            def fake_urlopen(req, timeout=None):
                return _HFakeResponse(
                    {
                        "id": gw_payment_id,
                        "order_id": order["gateway_order_id"],
                        "amount": 100050,
                        "currency": "INR",
                        "status": "captured",
                    }
                )

            monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
            monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
            monkeypatch.setattr(
                "app.adapters.payment_gateway.urllib.request.urlopen", fake_urlopen
            )
            res = client.post(
                f"/api/payments/orders/{order['id']}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": gw_payment_id},
            )
            assert res.status_code == 400, res.text
        with Session(engine) as session:
            saved = session.get(PaymentOrder, order["id"])
            assert saved is not None and saved.status == "CREATED"
        _h_no_payment_state(ctx)
    finally:
        _h_cleanup(ctx)


def test_hardening_verify_rejects_usd_currency_snapshot(monkeypatch):
    """Captured amount in USD must not settle an INR order (settlement currency match)."""
    _h_stub_create_order(monkeypatch)
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            order = _h_create_order(client, ctx)
            monkeypatch.setattr(
                "app.routes.payments.fetch_gateway_payment",
                lambda provider, pid: GatewayPaymentSnapshot(
                    gateway_provider=provider,
                    gateway_order_id=order["gateway_order_id"],
                    gateway_payment_id=pid,
                    amount_inr=1000,
                    currency="USD",
                    status="captured",
                ),
            )
            res = client.post(
                f"/api/payments/orders/{order['id']}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": f"pay_{uuid4().hex[:12]}"},
            )
            assert res.status_code == 400, res.text
        _h_no_payment_state(ctx)
    finally:
        _h_cleanup(ctx)


def test_hardening_verify_twice_same_gateway_payment_settles_once(monkeypatch):
    """Sequential double-verify with same gateway_payment_id: one SUCCESS, fee paid once."""
    _h_stub_create_order(monkeypatch)
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    gw_payment_id = f"pay_{uuid4().hex[:12]}"
    try:
        with TestClient(app) as client:
            order = _h_create_order(client, ctx)
            monkeypatch.setattr(
                "app.routes.payments.fetch_gateway_payment",
                lambda provider, pid: GatewayPaymentSnapshot(
                    gateway_provider=provider,
                    gateway_order_id=order["gateway_order_id"],
                    gateway_payment_id=pid,
                    amount_inr=1000,
                    currency="INR",
                    status="captured",
                ),
            )
            first = client.post(
                f"/api/payments/orders/{order['id']}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": gw_payment_id},
            )
            second = client.post(
                f"/api/payments/orders/{order['id']}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": gw_payment_id},
            )
            assert first.status_code == 200, first.text
            assert second.status_code == 200, second.text
            assert first.json()["id"] == second.json()["id"]
        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(
                    Payment.fee_id == ctx["fee_id"], Payment.status == "SUCCESS"
                )
            ).all()
            fee = session.get(FeeObligation, ctx["fee_id"])
            saved = session.get(PaymentOrder, order["id"])
            assert len(payments) == 1 and payments[0].amount == 1000
            assert fee is not None and fee.fee_status == "paid"
            assert saved is not None and saved.status == "PAID"
    finally:
        _h_cleanup(ctx)


def test_hardening_order_expiring_exactly_now_is_expired_on_new_create(monkeypatch):
    """expires_at == now counts as expired (now >= expires_at): old EXPIRED, fresh order made."""
    _h_stub_create_order(monkeypatch)
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            order = _h_create_order(client, ctx)
        with Session(engine) as session:
            saved = session.get(PaymentOrder, order["id"])
            assert saved is not None
            saved.expires_at = datetime.now(timezone.utc)  # boundary instant
            session.add(saved)
            session.commit()
        with TestClient(app) as client:
            renewed = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"], "amount": 400},
            )
            assert renewed.status_code == 200, renewed.text
            assert renewed.json()["id"] != order["id"]
        with Session(engine) as session:
            old = session.get(PaymentOrder, order["id"])
            assert old is not None and old.status == "EXPIRED"
    finally:
        _h_cleanup(ctx)


def test_hardening_verify_on_expired_order_must_not_settle(monkeypatch):
    """SECURE expectation: verify against an expired order is rejected, no SUCCESS payment.

    BUG EXPOSED if failing: verify_payment_order/settle_gateway_payment never
    check expires_at or EXPIRED status, so a captured payment settles anyway.
    """
    _h_stub_create_order(monkeypatch)
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            order = _h_create_order(client, ctx)
            with Session(engine) as session:
                saved = session.get(PaymentOrder, order["id"])
                assert saved is not None
                saved.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
                saved.status = "EXPIRED"
                session.add(saved)
                session.commit()
            monkeypatch.setattr(
                "app.routes.payments.fetch_gateway_payment",
                lambda provider, pid: GatewayPaymentSnapshot(
                    gateway_provider=provider,
                    gateway_order_id=order["gateway_order_id"],
                    gateway_payment_id=pid,
                    amount_inr=1000,
                    currency="INR",
                    status="captured",
                ),
            )
            res = client.post(
                f"/api/payments/orders/{order['id']}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": f"pay_{uuid4().hex[:12]}"},
            )
            assert res.status_code in {400, 409}, res.text
        _h_no_payment_state(ctx)
    finally:
        _h_cleanup(ctx)


def test_hardening_concurrent_same_idempotency_key_different_amount_single_winner():
    """Concurrent same key, different amounts (400 vs 500): exactly one 200, other 409."""
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    key = f"hard-idem-{uuid4().hex[:8]}"
    barrier = Barrier(2)
    try:
        with TestClient(app) as client:

            def run_pay(amount):
                barrier.wait(timeout=5)
                return client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": key},
                    json={
                        "amount": amount,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                fut400 = pool.submit(run_pay, 400)
                fut500 = pool.submit(run_pay, 500)
                responses = [fut400.result(), fut500.result()]

        assert sorted(r.status_code for r in responses) == [200, 409]
        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx["fee_id"])
            ).all()
            assert len(payments) == 1
            assert payments[0].amount in {400, 500}
    finally:
        _h_cleanup(ctx)


def test_hardening_reverse_refunded_or_unsettled_payment_is_409():
    """Reversing an already-REFUNDED payment -> 409; reversing FAILED (unsettled) -> 409.
    (REVERSED-again / parent-403 / cross-school-404 already covered in test_payment_security.)"""
    ctx = _h_setup_parent_with_fee(fee_amount=1000)
    try:
        with Session(engine) as session:
            refunded = Payment(
                amount=400,
                date_time="2026-12-01T00:00:00Z",
                fee_id=ctx["fee_id"],
                student_id=ctx["student_id"],
                school_id=ctx["school_id"],
                status="REFUNDED",
            )
            failed = Payment(
                amount=600,
                date_time="2026-12-01T00:00:00Z",
                fee_id=ctx["fee_id"],
                student_id=ctx["student_id"],
                school_id=ctx["school_id"],
                status="FAILED",
            )
            session.add_all([refunded, failed])
            session.commit()
            session.refresh(refunded)
            session.refresh(failed)
            refunded_id, failed_id = refunded.id, failed.id
        admin_headers = _h_admin_headers(ctx, "rev")
        with TestClient(app) as client:
            for pid in (refunded_id, failed_id):
                res = client.post(
                    f"/api/payments/{pid}/reverse",
                    headers=admin_headers,
                    json={"reason": "Hardening reversal probe"},
                )
                assert res.status_code == 409, f"payment {pid}: {res.status_code} {res.text}"
        with Session(engine) as session:
            assert session.get(Payment, refunded_id).status == "REFUNDED"  # type: ignore[union-attr]
            assert session.get(Payment, failed_id).status == "FAILED"  # type: ignore[union-attr]
    finally:
        _h_cleanup(ctx)
