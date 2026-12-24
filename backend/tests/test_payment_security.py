from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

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
def _reset_testclient_payment_rate_limit():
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


def _setup_parent_with_fee(fee_amount: int = 1000):
    create_db_and_tables()
    suffix = uuid4().hex[:8]
    with Session(engine) as session:
        school = School(name=f"Payment Security School {suffix}")
        session.add(school)
        session.flush()
        assert school.id is not None

        parent = ParentBlueprint(
            name="Pay Parent",
            phone=f"+9198{int(suffix, 16) % 10**8:08d}",
            school_id=school.id,
        )
        session.add(parent)
        session.flush()
        assert parent.id is not None

        user = User(
            email=f"pay-parent-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="parent",
            parent_id=parent.id,
            school_id=school.id,
        )
        student = StudentBlueprint(
            student_name="Pay Student",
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


def _cleanup_payment_fixture(ctx: dict) -> None:
    with Session(engine) as session:
        for row in session.exec(
            select(AuditLog).where(AuditLog.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(WebhookEvent).where(WebhookEvent.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(PaymentIdempotency).where(
                PaymentIdempotency.school_id == ctx["school_id"]
            )
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(PaymentOrder).where(PaymentOrder.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(Payment).where(Payment.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(FeeObligation).where(FeeObligation.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(StudentBlueprint).where(
                StudentBlueprint.school_id == ctx["school_id"]
            )
        ).all():
            session.delete(row)
        for row in session.exec(
            select(User).where(User.school_id == ctx["school_id"])
        ).all():
            session.delete(row)
        session.flush()
        for row in session.exec(
            select(ParentBlueprint).where(
                ParentBlueprint.school_id == ctx["school_id"]
            )
        ).all():
            session.delete(row)
        session.flush()
        school = session.get(School, ctx["school_id"])
        if school is not None:
            session.delete(school)
        session.commit()


def _stub_create_order(monkeypatch):
    """Fake Razorpay order creation for tests that only need a served order.

    The dedicated gateway-order tests below mock ``urlopen`` instead so the
    real ``create_order``/``_razorpay_post`` path is exercised.
    """

    def fake_create_order(amount_paise, receipt=None, notes=None):
        assert isinstance(amount_paise, int) and amount_paise > 0
        return f"order_fake_{uuid4().hex[:16]}"

    monkeypatch.setattr("app.routes.payments.create_order", fake_create_order)


def test_two_concurrent_payments_cannot_overpay_fee():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            barrier = Barrier(2)
            body = {
                "amount": 600,
                "date_time": "2026-12-10T10:00:00Z",
                "fee_id": ctx["fee_id"],
                "student_id": ctx["student_id"],
                "status": "SUCCESS",
            }

            def submit_pay():
                barrier.wait(timeout=5)
                return client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": f"race-over-{uuid4().hex[:8]}"},
                    json=body,
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(submit_pay)
                second = pool.submit(submit_pay)
                responses = [first.result(), second.result()]

        assert sorted(r.status_code for r in responses) == [200, 400]

        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx["fee_id"])
            ).all()
            fee = session.get(FeeObligation, ctx["fee_id"])
            assert len(payments) == 1
            assert payments[0].amount == 600
            assert fee is not None
            assert fee.fee_status == "partially_paid"
    finally:
        _cleanup_payment_fixture(ctx)


def test_two_concurrent_full_payments_create_only_one_payment():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            barrier = Barrier(2)
            body = {
                "amount": 1000,
                "date_time": "2026-12-10T10:00:00Z",
                "fee_id": ctx["fee_id"],
                "student_id": ctx["student_id"],
                "status": "SUCCESS",
            }

            def submit_pay():
                barrier.wait(timeout=5)
                return client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": f"race-full-{uuid4().hex[:8]}"},
                    json=body,
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(submit_pay)
                second = pool.submit(submit_pay)
                responses = [first.result(), second.result()]

        assert sorted(r.status_code for r in responses) == [200, 409]

        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx["fee_id"])
            ).all()
            fee = session.get(FeeObligation, ctx["fee_id"])
            assert len(payments) == 1
            assert fee is not None
            assert fee.fee_status == "paid"
    finally:
        _cleanup_payment_fixture(ctx)


def test_payment_idempotency_key_replays_once_and_rejects_mismatch():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            missing_res = client.post(
                "/api/payments/",
                headers=ctx["headers"],
                json={
                    "amount": 400,
                    "date_time": "2026-12-10T10:00:00Z",
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "status": "SUCCESS",
                },
            )
            assert missing_res.status_code == 400

            blank_headers = {**ctx["headers"], "Idempotency-Key": "   "}
            blank_res = client.post(
                "/api/payments/",
                headers=blank_headers,
                json={
                    "amount": 400,
                    "date_time": "2026-12-10T10:00:00Z",
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "status": "SUCCESS",
                },
            )
            assert blank_res.status_code == 400

            idem_headers = {**ctx["headers"], "Idempotency-Key": "pay-jan-400"}
            first = client.post(
                "/api/payments/",
                headers=idem_headers,
                json={
                    "amount": 400,
                    "date_time": "2026-12-10T10:00:00Z",
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "status": "SUCCESS",
                },
            )
            replay = client.post(
                "/api/payments/",
                headers=idem_headers,
                json={
                    "amount": 400,
                    "date_time": "2026-12-10T10:00:00Z",
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "status": "SUCCESS",
                },
            )
            assert first.status_code == 200
            assert replay.status_code == 200
            assert first.json()["id"] == replay.json()["id"]

            mismatch = client.post(
                "/api/payments/",
                headers=idem_headers,
                json={
                    "amount": 500,
                    "date_time": "2026-12-10T10:00:00Z",
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "status": "SUCCESS",
                },
            )
            assert mismatch.status_code == 409

        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx["fee_id"])
            ).all()
            assert len(payments) == 1
            assert payments[0].amount == 400
    finally:
        _cleanup_payment_fixture(ctx)


def test_payment_rejects_non_positive_amount_and_ignores_client_status_and_timestamp():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            for bad_amount in (0, -250):
                res = client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": f"bad-amt-{bad_amount}-1"},
                    json={
                        "amount": bad_amount,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                )
                assert res.status_code == 422

            spoofed_time = "1999-01-01T00:00:00Z"
            paid_res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "valid-spoof-time-1"},
                json={
                    "amount": 500,
                    "date_time": spoofed_time,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "status": "FAILED",
                },
            )
            assert paid_res.status_code == 200
            data = paid_res.json()
            assert data["status"] == "SUCCESS"
            assert data["date_time"] != spoofed_time
            assert "+" in data["date_time"] or data["date_time"].endswith("Z")
            assert data["paid_at"] is not None
    finally:
        _cleanup_payment_fixture(ctx)


def test_non_success_payments_do_not_block_remaining_fee_balance():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with Session(engine) as session:
            session.add(
                Payment(
                    amount=1000,
                    date_time="2026-12-01T00:00:00Z",
                    fee_id=ctx["fee_id"],
                    student_id=ctx["student_id"],
                    school_id=ctx["school_id"],
                    status="FAILED",
                )
            )
            session.commit()

        with TestClient(app) as client:
            res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "non-success-pay-1"},
                json={
                    "amount": 1000,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert res.status_code == 200
            assert res.json()["status"] == "SUCCESS"
    finally:
        _cleanup_payment_fixture(ctx)


def test_db_check_constraints_reject_non_positive_fee_and_payment_amounts():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with Session(engine) as session:
            session.add(
                FeeObligation(
                    student_id=ctx["student_id"],
                    school_id=ctx["school_id"],
                    fee_amount=0,
                    month="February",
                    academic_year=2026,
                    fee_type="tuition",
                    fee_status="pending",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        with Session(engine) as session:
            session.add(
                Payment(
                    amount=-100,
                    date_time="2026-12-12T00:00:00Z",
                    fee_id=ctx["fee_id"],
                    student_id=ctx["student_id"],
                    school_id=ctx["school_id"],
                    status="SUCCESS",
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        _cleanup_payment_fixture(ctx)


def test_db_restrict_foreign_keys_block_deleting_student_or_fee_with_children():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            pay_res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "fk-restrict-pay-1"},
                json={
                    "amount": 500,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert pay_res.status_code == 200

        with Session(engine) as session:
            fee = session.get(FeeObligation, ctx["fee_id"])
            assert fee is not None
            session.delete(fee)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        with Session(engine) as session:
            student = session.get(StudentBlueprint, ctx["student_id"])
            assert student is not None
            session.delete(student)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        _cleanup_payment_fixture(ctx)


def test_fee_state_machine_partial_paid_cancelled_and_admin_patch_guards():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    admin_id: int | None = None
    extra_fee_ids: list[int] = []
    try:
        with Session(engine) as session:
            admin = User(
                email=f"fee-state-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            session.add(admin)
            session.commit()
            session.refresh(admin)
            assert admin.id is not None
            admin_id = admin.id
            admin_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
            }

        with TestClient(app) as client:
            # Admin cannot create a fee already marked "paid"
            create_res = client.post(
                "/api/fees/",
                headers=admin_headers,
                json={
                    "student_id": ctx["student_id"],
                    "fee_amount": 500,
                    "month": "March",
                    "academic_year": 2026,
                    "fee_type": "tuition",
                    "fee_status": "paid",
                },
            )
            assert create_res.status_code == 200
            extra_fee_id = create_res.json()["id"]
            extra_fee_ids.append(extra_fee_id)
            assert create_res.json()["fee_status"] == "pending"

            # Unpaid fee can be cancelled and cannot be paid afterwards
            cancel_res = client.patch(
                f"/api/fees/{extra_fee_id}",
                headers=admin_headers,
                json={"fee_status": "cancelled"},
            )
            assert cancel_res.status_code == 200
            assert cancel_res.json()["fee_status"] == "cancelled"

            pay_cancelled = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "pay-cancelled-1"},
                json={
                    "amount": 500,
                    "fee_id": extra_fee_id,
                    "student_id": ctx["student_id"],
                },
            )
            assert pay_cancelled.status_code == 409

            # Partial payment moves pending -> partially_paid
            first_partial = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "partial-first-400"},
                json={
                    "amount": 400,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert first_partial.status_code == 200
            fee_res = client.get(f"/api/fees/{ctx['fee_id']}", headers=admin_headers)
            assert fee_res.status_code == 200
            assert fee_res.json()["fee_status"] == "partially_paid"

            list_partial = client.get(
                "/api/fees/?fee_status=partially_paid", headers=admin_headers
            )
            assert list_partial.status_code == 200
            assert any(row["id"] == ctx["fee_id"] for row in list_partial.json()["data"])

            # Admin cannot shrink fee_amount below already_paid or cancel after payment
            assert (
                client.patch(
                    f"/api/fees/{ctx['fee_id']}",
                    headers=admin_headers,
                    json={"fee_amount": 300},
                ).status_code
                == 409
            )
            assert (
                client.patch(
                    f"/api/fees/{ctx['fee_id']}",
                    headers=admin_headers,
                    json={"fee_status": "cancelled"},
                ).status_code
                == 409
            )

            # Second partial completes payment -> paid
            second_partial = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "partial-second-600"},
                json={
                    "amount": 600,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert second_partial.status_code == 200
            assert (
                client.get(f"/api/fees/{ctx['fee_id']}", headers=admin_headers).json()[
                    "fee_status"
                ]
                == "paid"
            )

            # Paid fee cannot have amount modified or status reverted
            assert (
                client.patch(
                    f"/api/fees/{ctx['fee_id']}",
                    headers=admin_headers,
                    json={"fee_amount": 1200},
                ).status_code
                == 409
            )
            assert (
                client.patch(
                    f"/api/fees/{ctx['fee_id']}",
                    headers=admin_headers,
                    json={"fee_status": "pending"},
                ).status_code
                == 409
            )
    finally:
        with Session(engine) as session:
            for row in session.exec(
                select(AuditLog).where(AuditLog.school_id == ctx["school_id"])
            ).all():
                session.delete(row)
            session.flush()
            for fid in extra_fee_ids:
                fee = session.get(FeeObligation, fid)
                if fee is not None:
                    session.delete(fee)
            if admin_id is not None:
                admin_row = session.get(User, admin_id)
                if admin_row is not None:
                    session.delete(admin_row)
            session.commit()
        _cleanup_payment_fixture(ctx)


def test_concurrent_delete_fee_and_payment_cannot_delete_paid_fee():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    admin_id: int | None = None
    try:
        with Session(engine) as session:
            admin = User(
                email=f"fee-del-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            session.add(admin)
            session.commit()
            session.refresh(admin)
            assert admin.id is not None
            admin_id = admin.id
            admin_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
            }

        barrier = Barrier(2)
        with TestClient(app) as client:
            def run_pay():
                barrier.wait(timeout=5)
                return client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": "del-fee-race-1"},
                    json={
                        "amount": 1000,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                )

            def run_delete():
                barrier.wait(timeout=5)
                return client.delete(
                    f"/api/fees/{ctx['fee_id']}",
                    headers=admin_headers,
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                pay_fut = pool.submit(run_pay)
                del_fut = pool.submit(run_delete)
                pay_res = pay_fut.result()
                del_res = del_fut.result()

        # Either payment won (200 pay, 409 delete) OR delete won first (200 delete, 404 pay)
        assert (pay_res.status_code, del_res.status_code) in {(200, 409), (404, 200)}
    finally:
        _cleanup_payment_fixture(ctx)


def test_fee_and_payment_payloads_reject_unknown_extra_fields():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    admin_id: int | None = None
    try:
        with Session(engine) as session:
            admin = User(
                email=f"extra-forbid-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            session.add(admin)
            session.commit()
            session.refresh(admin)
            assert admin.id is not None
            admin_id = admin.id
            admin_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
            }

        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/fees/",
                    headers=admin_headers,
                    json={
                        "student_id": ctx["student_id"],
                        "fee_amount": 500,
                        "month": "April",
                        "academic_year": 2026,
                        "fee_type": "tuition",
                        "unexpected_field": True,
                    },
                ).status_code
                == 422
            )
            assert (
                client.patch(
                    f"/api/fees/{ctx['fee_id']}",
                    headers=admin_headers,
                    json={"fee_amount": 1100, "school_id": 999},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/fees/assign",
                    headers=admin_headers,
                    json={
                        "target_class": "Class 4",
                        "target_month": "April",
                        "assign_fees": 500,
                        "academic_year": 2026,
                        "school_id": 999,
                    },
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": "extra-hack-pay-1"},
                    json={
                        "amount": 500,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                        "extra_hack": 1,
                    },
                ).status_code
                == 422
            )
    finally:
        _cleanup_payment_fixture(ctx)


def test_concurrent_assign_fees_does_not_duplicate_class_fees():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    admin_id: int | None = None
    try:
        with Session(engine) as session:
            admin = User(
                email=f"assign-race-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            session.add(admin)
            session.commit()
            session.refresh(admin)
            assert admin.id is not None
            admin_id = admin.id
            admin_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
            }

        barrier = Barrier(2)
        with TestClient(app) as client:
            def run_assign():
                barrier.wait(timeout=5)
                return client.post(
                    "/api/fees/assign",
                    headers=admin_headers,
                    json={
                        "target_class": "Class 4",
                        "target_month": "May",
                        "assign_fees": 1200,
                        "academic_year": 2026,
                    },
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(run_assign)
                second = pool.submit(run_assign)
                responses = [first.result(), second.result()]

        assert sorted(r.status_code for r in responses) == [200, 409]
        with Session(engine) as session:
            may_fees = session.exec(
                select(FeeObligation).where(
                    FeeObligation.student_id == ctx["student_id"],
                    FeeObligation.month == "May",
                    FeeObligation.academic_year == 2026,
                )
            ).all()
            assert len(may_fees) == 1
            assert may_fees[0].fee_amount == 1200
    finally:
        _cleanup_payment_fixture(ctx)


def test_payment_derives_student_from_fee_and_denies_unauthorized_actors():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    other_ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    extra_user_ids: list[int] = []
    try:
        with Session(engine) as session:
            # Same-school unlinked parent (parent_id=None)
            unlinked_parent = User(
                email=f"unlinked-parent-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="parent",
                parent_id=None,
                school_id=ctx["school_id"],
            )
            # Same-school second parent
            other_parent_bp = ParentBlueprint(
                name="Other Same School Parent",
                phone=f"+9197{int(suffix, 16) % 10**8:08d}",
                school_id=ctx["school_id"],
            )
            session.add(unlinked_parent)
            session.add(other_parent_bp)
            session.flush()
            assert unlinked_parent.id is not None and other_parent_bp.id is not None
            extra_user_ids.append(unlinked_parent.id)

            same_school_other_parent = User(
                email=f"other-same-parent-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="parent",
                parent_id=other_parent_bp.id,
                school_id=ctx["school_id"],
            )
            session.add(same_school_other_parent)
            session.commit()
            session.refresh(same_school_other_parent)
            assert same_school_other_parent.id is not None
            extra_user_ids.append(same_school_other_parent.id)

            unlinked_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': unlinked_parent.email, 'role': 'parent'})}"
            }
            same_school_other_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': same_school_other_parent.email, 'role': 'parent'})}"
            }
            other_parent_bp_id = other_parent_bp.id

        with TestClient(app) as client:
            # Unlinked parent, same-school other parent, and cross-school parent denied
            for bad_headers, expected_status in (
                (unlinked_headers, 403),
                (same_school_other_headers, 403),
                (other_ctx["headers"], 404),
            ):
                assert (
                    client.get(
                        f"/api/fees/{ctx['fee_id']}", headers=bad_headers
                    ).status_code
                    == expected_status
                )
                assert (
                    client.post(
                        "/api/payments/",
                        headers={**bad_headers, "Idempotency-Key": "unauth-actor-pay-1"},
                        json={
                            "amount": 300,
                            "fee_id": ctx["fee_id"],
                            "student_id": ctx["student_id"],
                        },
                    ).status_code
                    == expected_status
                )

            # Parent spoofing another student_id still attaches payment to fee's real student
            spoof_res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": "spoof-student-pay-1"},
                json={
                    "amount": 400,
                    "fee_id": ctx["fee_id"],
                    "student_id": other_ctx["student_id"],
                },
            )
            assert spoof_res.status_code == 200
            assert spoof_res.json()["student_id"] == ctx["student_id"]
            assert spoof_res.json()["school_id"] == ctx["school_id"]

        # Inactive school blocks authenticated parent fee/payment access (403)
        with Session(engine) as session:
            school = session.get(School, ctx["school_id"])
            assert school is not None
            school.is_active = False
            session.add(school)
            session.commit()

        with TestClient(app) as client:
            assert (
                client.get(
                    f"/api/fees/{ctx['fee_id']}", headers=ctx["headers"]
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": "inactive-school-pay-1"},
                    json={
                        "amount": 200,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                ).status_code
                == 403
            )
    finally:
        with Session(engine) as session:
            for uid in extra_user_ids:
                user_row = session.get(User, uid)
                if user_row is not None:
                    session.delete(user_row)
            session.flush()
            bp = session.get(ParentBlueprint, other_parent_bp_id)
            if bp is not None:
                session.delete(bp)
            session.commit()
        _cleanup_payment_fixture(ctx)
        _cleanup_payment_fixture(other_ctx)


def test_payment_endpoint_enforces_per_user_rate_limit(monkeypatch):
    from app.models.rate_limit import RateLimitEvent
    from app.rate_limiter import PAYMENT_USER_LIMIT
    from app.routes import payments as payments_routes
    from sqlmodel import col, delete

    ctx = _setup_parent_with_fee(fee_amount=10000)
    suffix = uuid4().hex[:8]
    test_ip = f"198.51.100.{int(suffix[:2], 16) % 200 + 10}"
    monkeypatch.setattr(payments_routes, "get_client_ip", lambda _req: test_ip)
    try:
        with TestClient(app) as client:
            for idx in range(PAYMENT_USER_LIMIT):
                res = client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": f"rate-limit-{idx:02d}-{suffix}"},
                    json={
                        "amount": 1,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                )
                assert res.status_code == 200

            blocked = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": f"rate-limit-blk-{suffix}"},
                json={
                    "amount": 1,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert blocked.status_code == 429
    finally:
        with Session(engine) as session:
            session.exec(
                delete(RateLimitEvent).where(
                    col(RateLimitEvent.ip_address).in_(
                        [
                            f"payment-user:{ctx['user_id']}",
                            f"payment-ip:{test_ip}",
                        ]
                    )
                )
            )
            session.commit()
        _cleanup_payment_fixture(ctx)


def test_idempotency_key_min_length_non_poisoning_and_ttl_cleanup():
    from datetime import datetime, timedelta, timezone
    from app.cleanup import cleanup_expired_records

    ctx = _setup_parent_with_fee(fee_amount=1000)
    key = f"retry-safe-{uuid4().hex[:8]}"
    try:
        with TestClient(app) as client:
            # Too short key (< 8 chars) rejected cleanly
            assert (
                client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": "short1"},
                    json={
                        "amount": 200,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                ).status_code
                == 400
            )

            # 400 over-balance failure must NOT poison the idempotency key
            over_res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": key},
                json={
                    "amount": 1500,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert over_res.status_code == 400

            # Retrying with same key and valid amount succeeds and stores hash + expires_at
            ok_res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": key},
                json={
                    "amount": 500,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert ok_res.status_code == 200
            payment_id = ok_res.json()["id"]

        with Session(engine) as session:
            idem = session.exec(
                select(PaymentIdempotency).where(
                    PaymentIdempotency.idempotency_key == key
                )
            ).first()
            assert idem is not None
            assert idem.payment_id == payment_id
            assert len(idem.request_hash) == 64
            idem.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            session.add(idem)
            session.commit()

            counts = cleanup_expired_records(session)
            assert counts["payment_idempotency"] >= 1
            assert (
                session.exec(
                    select(PaymentIdempotency).where(
                        PaymentIdempotency.idempotency_key == key
                    )
                ).first()
                is None
            )
    finally:
        _cleanup_payment_fixture(ctx)


def test_concurrent_same_idempotency_key_returns_single_payment():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    key = f"concurrent-idem-{uuid4().hex[:8]}"
    try:
        barrier = Barrier(2)
        with TestClient(app) as client:
            def run_pay():
                barrier.wait(timeout=5)
                return client.post(
                    "/api/payments/",
                    headers={**ctx["headers"], "Idempotency-Key": key},
                    json={
                        "amount": 500,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(run_pay)
                second = pool.submit(run_pay)
                responses = [first.result(), second.result()]

        assert [r.status_code for r in responses] == [200, 200]
        assert responses[0].json()["id"] == responses[1].json()["id"]
        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx["fee_id"])
            ).all()
            assert len(payments) == 1
    finally:
        _cleanup_payment_fixture(ctx)


def test_simulated_payment_kill_switch_blocks_parents_but_allows_admin_manual_receipt(
    monkeypatch,
):
    ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    admin_id: int | None = None
    try:
        with Session(engine) as session:
            admin = User(
                email=f"manual-pay-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            session.add(admin)
            session.commit()
            session.refresh(admin)
            assert admin.id is not None
            admin_id = admin.id
            admin_headers = {
                "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
            }

        monkeypatch.setenv("ALLOW_SIMULATED_PAYMENTS", "false")
        with TestClient(app) as client:
            parent_blocked = client.post(
                "/api/payments/",
                headers=ctx["headers"],
                json={
                    "amount": 500,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert parent_blocked.status_code == 403

            admin_ok = client.post(
                "/api/payments/",
                headers={**admin_headers, "Idempotency-Key": "admin-manual-pay-1"},
                json={
                    "amount": 500,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert admin_ok.status_code == 200
            body = admin_ok.json()
            assert body["payment_mode"] == "manual_cash_bank"
            assert body["recorded_by_user_id"] == admin_id

        monkeypatch.delenv("ALLOW_SIMULATED_PAYMENTS", raising=False)
        monkeypatch.setenv("ENVIRONMENT", "production")
        with TestClient(app) as client:
            prod_blocked = client.post(
                "/api/payments/",
                headers=ctx["headers"],
                json={
                    "amount": 500,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert prod_blocked.status_code == 403
    finally:
        _cleanup_payment_fixture(ctx)


def test_duplicate_gateway_payment_id_is_rejected_by_db_unique_constraint():
    ctx = _setup_parent_with_fee(fee_amount=1000)
    gw_payment_id = f"pay_test_{uuid4().hex[:10]}"
    try:
        with Session(engine) as session:
            session.add(
                Payment(
                    amount=500,
                    date_time="2026-12-12T00:00:00Z",
                    fee_id=ctx["fee_id"],
                    student_id=ctx["student_id"],
                    school_id=ctx["school_id"],
                    status="SUCCESS",
                    payment_mode="gateway",
                    gateway_provider="razorpay",
                    gateway_order_id="order_1",
                    gateway_payment_id=gw_payment_id,
                )
            )
            session.commit()

        with Session(engine) as session:
            session.add(
                Payment(
                    amount=500,
                    date_time="2026-12-12T00:00:01Z",
                    fee_id=ctx["fee_id"],
                    student_id=ctx["student_id"],
                    school_id=ctx["school_id"],
                    status="SUCCESS",
                    payment_mode="gateway",
                    gateway_provider="razorpay",
                    gateway_order_id="order_1",
                    gateway_payment_id=gw_payment_id,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        _cleanup_payment_fixture(ctx)


def test_payment_order_two_tab_reuse_expiry_and_guards(monkeypatch):
    from datetime import datetime, timedelta, timezone

    _stub_create_order(monkeypatch)

    ctx = _setup_parent_with_fee(fee_amount=1000)
    other_ctx = _setup_parent_with_fee(fee_amount=1000)
    monkeypatch.setenv("ALLOW_SIMULATED_PAYMENTS", "false")
    try:
        with TestClient(app) as client:
            # Extra field rejected (422) and cross-school parent denied (404)
            assert (
                client.post(
                    "/api/payments/orders",
                    headers=ctx["headers"],
                    json={"fee_id": ctx["fee_id"], "school_id": 999},
                ).status_code
                == 422
            )
            assert (
                client.post(
                    "/api/payments/orders",
                    headers=other_ctx["headers"],
                    json={"fee_id": ctx["fee_id"]},
                ).status_code
                == 404
            )
            # Over-balance rejected (400)
            assert (
                client.post(
                    "/api/payments/orders",
                    headers=ctx["headers"],
                    json={"fee_id": ctx["fee_id"], "amount": 1500},
                ).status_code
                == 400
            )

            # Tab 1 creates order even when simulated payments are disabled
            tab1 = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert tab1.status_code == 200
            order1 = tab1.json()
            assert order1["expected_amount"] == 1000
            assert order1["currency"] == "INR"
            assert order1["status"] == "CREATED"
            assert order1["gateway_order_id"] is not None

            # Tab 2 with matching amount reuses the exact same active order
            tab2 = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"], "amount": 1000},
            )
            assert tab2.status_code == 200
            assert tab2.json()["id"] == order1["id"]
            assert tab2.json()["gateway_order_id"] == order1["gateway_order_id"]

            # Active order with a different amount returns 409 Conflict
            diff_amount = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"], "amount": 400},
            )
            assert diff_amount.status_code == 409

        # Expire active order and verify next checkout marks it EXPIRED and creates a fresh one
        with Session(engine) as session:
            saved_order = session.get(PaymentOrder, order1["id"])
            assert saved_order is not None
            saved_order.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            session.add(saved_order)
            session.commit()

        with TestClient(app) as client:
            renewed = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"], "amount": 400},
            )
            assert renewed.status_code == 200
            assert renewed.json()["id"] != order1["id"]
            assert renewed.json()["expected_amount"] == 400

        with Session(engine) as session:
            old_row = session.get(PaymentOrder, order1["id"])
            assert old_row is not None
            assert old_row.status == "EXPIRED"
    finally:
        _cleanup_payment_fixture(ctx)
        _cleanup_payment_fixture(other_ctx)


def test_concurrent_payment_order_creation_creates_only_one_active_order(monkeypatch):
    _stub_create_order(monkeypatch)
    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        barrier = Barrier(2)
        with TestClient(app) as client:
            def run_order():
                barrier.wait(timeout=5)
                return client.post(
                    "/api/payments/orders",
                    headers=ctx["headers"],
                    json={"fee_id": ctx["fee_id"], "amount": 1000},
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(run_order)
                second = pool.submit(run_order)
                responses = [first.result(), second.result()]

        assert [r.status_code for r in responses] == [200, 200]
        assert responses[0].json()["id"] == responses[1].json()["id"]
        with Session(engine) as session:
            orders = session.exec(
                select(PaymentOrder).where(PaymentOrder.fee_id == ctx["fee_id"])
            ).all()
            assert len(orders) == 1
    finally:
        _cleanup_payment_fixture(ctx)

def test_create_payment_order_uses_real_gateway_order_id(monkeypatch):
    import base64
    import json

    ctx = _setup_parent_with_fee(fee_amount=1000)
    gateway_order_id = f"order_real_{uuid4().hex[:12]}"
    captured = {}

    class FakeGatewayResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": gateway_order_id,
                    "amount": 100000,
                    "currency": "INR",
                    "status": "created",
                }
            ).encode("utf-8")

    def fake_urlopen(req, timeout=None):
        captured["req"] = req
        captured["timeout"] = timeout
        return FakeGatewayResponse()

    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen",
            fake_urlopen,
        )
        with TestClient(app) as client:
            res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["gateway_order_id"] == gateway_order_id
            assert body["expected_amount"] == 1000
            assert body["status"] == "CREATED"

        req = captured["req"]
        assert req.full_url == "https://api.razorpay.com/v1/orders"
        assert req.get_method() == "POST"
        assert captured["timeout"] == 10
        expected_auth = "Basic " + base64.b64encode(
            b"rzp_test_id:rzp_test_secret"
        ).decode("ascii")
        assert req.get_header("Authorization") == expected_auth
        sent = json.loads(req.data.decode("utf-8"))
        assert sent == {
            "amount": 100000,
            "currency": "INR",
            "receipt": f"feeease_fee_{ctx['fee_id']}",
            "notes": {
                "fee_id": str(ctx["fee_id"]),
                "school_id": str(ctx["school_id"]),
            },
        }

        with Session(engine) as session:
            orders = session.exec(
                select(PaymentOrder).where(
                    PaymentOrder.school_id == ctx["school_id"]
                )
            ).all()
            assert len(orders) == 1
            assert orders[0].gateway_order_id == gateway_order_id
    finally:
        _cleanup_payment_fixture(ctx)


def test_create_payment_order_gateway_failure_leaves_no_db_writes(monkeypatch):
    import urllib.error

    ctx = _setup_parent_with_fee(fee_amount=1000)

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url, 500, "boom", hdrs=None, fp=None
        )

    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen",
            fake_urlopen,
        )
        with TestClient(app) as client:
            res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert res.status_code == 502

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
        _cleanup_payment_fixture(ctx)


def test_create_payment_order_gateway_timeout_leaves_no_db_writes(monkeypatch):
    ctx = _setup_parent_with_fee(fee_amount=1000)

    def fake_urlopen(req, timeout=None):
        raise TimeoutError("Simulated Razorpay timeout")

    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen",
            fake_urlopen,
        )
        with TestClient(app) as client:
            res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert res.status_code == 502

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
        _cleanup_payment_fixture(ctx)

def test_create_payment_order_rejects_mismatched_gateway_amount(monkeypatch):
    import json

    ctx = _setup_parent_with_fee(fee_amount=1000)

    class FakeGatewayResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(
                {
                    "id": f"order_mismatch_{uuid4().hex[:12]}",
                    "amount": 99900,
                    "currency": "INR",
                    "status": "created",
                }
            ).encode("utf-8")

    def fake_urlopen(req, timeout=None):
        return FakeGatewayResponse()

    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen",
            fake_urlopen,
        )
        with TestClient(app) as client:
            res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert res.status_code == 502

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
        _cleanup_payment_fixture(ctx)


def test_create_payment_order_gateway_auth_failure_is_503(monkeypatch):
    import urllib.error

    ctx = _setup_parent_with_fee(fee_amount=1000)

    def fake_urlopen(req, timeout=None):
        raise urllib.error.HTTPError(
            req.full_url, 401, "unauthorized", hdrs=None, fp=None
        )

    try:
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", "wrong_secret")
        monkeypatch.setattr(
            "app.adapters.payment_gateway.urllib.request.urlopen",
            fake_urlopen,
        )
        with TestClient(app) as client:
            res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert res.status_code == 503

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
        _cleanup_payment_fixture(ctx)


def _sign_razorpay_webhook(raw_body: bytes, secret: str) -> str:
    import hashlib
    import hmac

    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def test_webhook_security_guards_and_idempotent_replay(monkeypatch):
    from datetime import datetime, timezone
    import json

    _stub_create_order(monkeypatch)

    ctx_a = _setup_parent_with_fee(fee_amount=1000)
    ctx_b = _setup_parent_with_fee(fee_amount=1000)
    secret_a = f"whsec_a_{uuid4().hex[:8]}"
    secret_b = f"whsec_b_{uuid4().hex[:8]}"
    try:
        with Session(engine) as session:
            school_a = session.get(School, ctx_a["school_id"])
            school_b = session.get(School, ctx_b["school_id"])
            assert school_a is not None and school_b is not None
            school_a.webhook_secret = secret_a
            school_b.webhook_secret = secret_b
            session.add_all([school_a, school_b])
            session.commit()

        with TestClient(app) as client:
            order_res = client.post(
                "/api/payments/orders",
                headers=ctx_a["headers"],
                json={"fee_id": ctx_a["fee_id"]},
            )
            assert order_res.status_code == 200
            gateway_order_id = order_res.json()["gateway_order_id"]

            now_ts = int(datetime.now(timezone.utc).timestamp())
            body_obj = {
                "event": "payment.captured",
                "created_at": now_ts,
                "payload": {
                    "payment": {
                        "entity": {
                            "id": f"pay_{uuid4().hex[:12]}",
                            "order_id": gateway_order_id,
                            "amount": 100000,
                            "currency": "INR",
                            "status": "captured",
                        }
                    }
                },
            }
            raw_body = json.dumps(body_obj, separators=(",", ":")).encode("utf-8")
            sig_a = _sign_razorpay_webhook(raw_body, secret_a)
            event_id = f"evt_{uuid4().hex[:12]}"

            # Oversized payload (> 1 MB) returns 413
            oversized = client.post(
                f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                content=b"x" * (1_048_576 + 10),
                headers={"X-Razorpay-Signature": sig_a, "X-Razorpay-Event-Id": event_id},
            )
            assert oversized.status_code == 413

            # Missing or tampered signature returns 401
            assert (
                client.post(
                    f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                    content=raw_body,
                    headers={"X-Razorpay-Signature": "bad_sig", "X-Razorpay-Event-Id": event_id},
                ).status_code
                == 401
            )

            # Stale timestamp (> 5 min old) even with valid HMAC returns 401
            stale_body = json.dumps({**body_obj, "created_at": now_ts - 360}).encode("utf-8")
            stale_res = client.post(
                f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                content=stale_body,
                headers={
                    "X-Razorpay-Signature": _sign_razorpay_webhook(stale_body, secret_a),
                    "X-Razorpay-Event-Id": f"evt_stale_{uuid4().hex[:6]}",
                },
            )
            assert stale_res.status_code == 401

            # School B cannot settle School A's order (wrong secret -> 401; own secret -> 404)
            assert (
                client.post(
                    f"/api/webhooks/razorpay/{ctx_b['school_id']}",
                    content=raw_body,
                    headers={"X-Razorpay-Signature": sig_a, "X-Razorpay-Event-Id": event_id},
                ).status_code
                == 401
            )
            assert (
                client.post(
                    f"/api/webhooks/razorpay/{ctx_b['school_id']}",
                    content=raw_body,
                    headers={
                        "X-Razorpay-Signature": _sign_razorpay_webhook(raw_body, secret_b),
                        "X-Razorpay-Event-Id": event_id,
                    },
                ).status_code
                == 404
            )

            # Amount mismatch (90000 paise != 100000 expected) returns 400
            mismatch_obj = {
                **body_obj,
                "payload": {
                    "payment": {
                        "entity": {
                            **body_obj["payload"]["payment"]["entity"],
                            "amount": 90000,
                        }
                    }
                },
            }
            mismatch_body = json.dumps(mismatch_obj).encode("utf-8")
            assert (
                client.post(
                    f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                    content=mismatch_body,
                    headers={
                        "X-Razorpay-Signature": _sign_razorpay_webhook(mismatch_body, secret_a),
                        "X-Razorpay-Event-Id": f"evt_mm_{uuid4().hex[:6]}",
                    },
                ).status_code
                == 400
            )

            # Valid signed webhook credits payment once; replay of same event_id returns 200 without duplicating
            first = client.post(
                f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                content=raw_body,
                headers={"X-Razorpay-Signature": sig_a, "X-Razorpay-Event-Id": event_id},
            )
            assert first.status_code == 200
            assert first.json()["duplicate"] is False

            replay = client.post(
                f"/api/webhooks/razorpay/{ctx_a['school_id']}",
                content=raw_body,
                headers={"X-Razorpay-Signature": sig_a, "X-Razorpay-Event-Id": event_id},
            )
            assert replay.status_code == 200
            assert replay.json()["duplicate"] is True

        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx_a["fee_id"])
            ).all()
            fee = session.get(FeeObligation, ctx_a["fee_id"])
            order = session.get(PaymentOrder, order_res.json()["id"])
            assert len(payments) == 1
            assert payments[0].payment_mode == "gateway"
            assert fee is not None and fee.fee_status == "paid"
            assert order is not None and order.status == "PAID"
    finally:
        _cleanup_payment_fixture(ctx_a)
        _cleanup_payment_fixture(ctx_b)


def test_verify_and_webhook_race_settle_once_with_invalid_signature_guard(monkeypatch):
    from datetime import datetime, timezone
    import hashlib
    import hmac
    import json
    from app.adapters.payment_gateway import GatewayPaymentSnapshot

    _stub_create_order(monkeypatch)
    ctx = _setup_parent_with_fee(fee_amount=1000)
    other_ctx = _setup_parent_with_fee(fee_amount=1000)
    webhook_secret = f"whsec_race_{uuid4().hex[:8]}"
    key_secret = "rzp_test_secret_123"
    gateway_payment_id = f"pay_race_{uuid4().hex[:10]}"
    try:
        monkeypatch.setenv("ALLOW_SIMULATED_PAYMENTS", "false")
        monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_id")
        monkeypatch.setenv("RAZORPAY_KEY_SECRET", key_secret)
        with Session(engine) as session:
            school = session.get(School, ctx["school_id"])
            assert school is not None
            school.webhook_secret = webhook_secret
            session.add(school)
            session.commit()

        with TestClient(app) as client:
            order_res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert order_res.status_code == 200
            order_id = order_res.json()["id"]
            gateway_order_id = order_res.json()["gateway_order_id"]

            monkeypatch.setattr(
                "app.routes.payments.fetch_gateway_payment",
                lambda provider, payment_id: GatewayPaymentSnapshot(
                    gateway_provider=provider,
                    gateway_order_id=gateway_order_id,
                    gateway_payment_id=payment_id,
                    amount_inr=1000,
                    currency="INR",
                    status="captured",
                ),
            )

            # Cross-school parent cannot verify another school's order (404)
            assert (
                client.post(
                    f"/api/payments/orders/{order_id}/verify",
                    headers=other_ctx["headers"],
                    json={"gateway_payment_id": gateway_payment_id},
                ).status_code
                == 404
            )

            # Bad checkout callback signature rejected (401)
            assert (
                client.post(
                    f"/api/payments/orders/{order_id}/verify",
                    headers=ctx["headers"],
                    json={
                        "gateway_payment_id": gateway_payment_id,
                        "gateway_signature": "tampered",
                    },
                ).status_code
                == 401
            )

            valid_checkout_sig = hmac.new(
                key_secret.encode("utf-8"),
                f"{gateway_order_id}|{gateway_payment_id}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            raw_webhook = json.dumps(
                {
                    "event": "payment.captured",
                    "created_at": int(datetime.now(timezone.utc).timestamp()),
                    "payload": {
                        "payment": {
                            "entity": {
                                "id": gateway_payment_id,
                                "order_id": gateway_order_id,
                                "amount": 100000,
                                "currency": "INR",
                                "status": "captured",
                            }
                        }
                    },
                }
            ).encode("utf-8")
            webhook_sig = _sign_razorpay_webhook(raw_webhook, webhook_secret)
            event_id = f"evt_race_{uuid4().hex[:8]}"

            barrier = Barrier(2)

            def call_verify():
                barrier.wait(timeout=5)
                return client.post(
                    f"/api/payments/orders/{order_id}/verify",
                    headers=ctx["headers"],
                    json={
                        "gateway_payment_id": gateway_payment_id,
                        "gateway_signature": valid_checkout_sig,
                    },
                )

            def call_webhook():
                barrier.wait(timeout=5)
                return client.post(
                    f"/api/webhooks/razorpay/{ctx['school_id']}",
                    content=raw_webhook,
                    headers={
                        "X-Razorpay-Signature": webhook_sig,
                        "X-Razorpay-Event-Id": event_id,
                    },
                )

            with ThreadPoolExecutor(max_workers=2) as pool:
                v_fut = pool.submit(call_verify)
                w_fut = pool.submit(call_webhook)
                v_res, w_res = v_fut.result(), w_fut.result()

            assert v_res.status_code == 200
            assert w_res.status_code == 200
            assert v_res.json()["id"] == w_res.json()["payment_id"]

        with Session(engine) as session:
            payments = session.exec(
                select(Payment).where(Payment.fee_id == ctx["fee_id"])
            ).all()
            assert len(payments) == 1
            assert payments[0].gateway_payment_id == gateway_payment_id
    finally:
        _cleanup_payment_fixture(ctx)
        _cleanup_payment_fixture(other_ctx)


def test_late_payment_failed_and_late_overpayment_recovery(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import json

    _stub_create_order(monkeypatch)

    ctx_paid = _setup_parent_with_fee(fee_amount=1000)
    ctx_late = _setup_parent_with_fee(fee_amount=1000)
    secret_paid = f"whsec_p_{uuid4().hex[:8]}"
    secret_late = f"whsec_l_{uuid4().hex[:8]}"
    try:
        with Session(engine) as session:
            for school_id, secret in (
                (ctx_paid["school_id"], secret_paid),
                (ctx_late["school_id"], secret_late),
            ):
                school = session.get(School, school_id)
                assert school is not None
                school.webhook_secret = secret
                session.add(school)
            session.commit()

        with TestClient(app) as client:
            # 1) payment.failed on open order marks FAILED; then late payment.failed after PAID never downgrades
            fail_order = client.post(
                "/api/payments/orders",
                headers=ctx_paid["headers"],
                json={"fee_id": ctx_paid["fee_id"]},
            )
            assert fail_order.status_code == 200
            fail_gw_order = fail_order.json()["gateway_order_id"]

            now_ts = int(datetime.now(timezone.utc).timestamp())
            fail_body = json.dumps(
                {
                    "event": "payment.failed",
                    "created_at": now_ts,
                    "payload": {
                        "payment": {
                            "entity": {
                                "id": f"pay_fail_{uuid4().hex[:8]}",
                                "order_id": fail_gw_order,
                            }
                        }
                    },
                }
            ).encode("utf-8")
            fail_res = client.post(
                f"/api/webhooks/razorpay/{ctx_paid['school_id']}",
                content=fail_body,
                headers={
                    "X-Razorpay-Signature": _sign_razorpay_webhook(fail_body, secret_paid),
                    "X-Razorpay-Event-Id": f"evt_fail_{uuid4().hex[:8]}",
                },
            )
            assert fail_res.status_code == 200
            assert fail_res.json()["ignored_late_failure"] is False

            # After FAILED, parent can create a new active order and pay it
            ok_order = client.post(
                "/api/payments/orders",
                headers=ctx_paid["headers"],
                json={"fee_id": ctx_paid["fee_id"]},
            )
            assert ok_order.status_code == 200
            ok_gw_order = ok_order.json()["gateway_order_id"]

            cap_body = json.dumps(
                {
                    "event": "payment.captured",
                    "created_at": now_ts,
                    "payload": {
                        "payment": {
                            "entity": {
                                "id": f"pay_ok_{uuid4().hex[:8]}",
                                "order_id": ok_gw_order,
                                "amount": 100000,
                                "currency": "INR",
                                "status": "captured",
                            }
                        }
                    },
                }
            ).encode("utf-8")
            assert (
                client.post(
                    f"/api/webhooks/razorpay/{ctx_paid['school_id']}",
                    content=cap_body,
                    headers={
                        "X-Razorpay-Signature": _sign_razorpay_webhook(cap_body, secret_paid),
                        "X-Razorpay-Event-Id": f"evt_cap_{uuid4().hex[:8]}",
                    },
                ).status_code
                == 200
            )

            late_fail_event = f"evt_late_fail_{uuid4().hex[:8]}"
            late_fail_body = json.dumps(
                {
                    "event": "payment.failed",
                    "created_at": now_ts,
                    "payload": {
                        "payment": {
                            "entity": {
                                "id": f"pay_late_fail_{uuid4().hex[:8]}",
                                "order_id": ok_gw_order,
                            }
                        }
                    },
                }
            ).encode("utf-8")
            late_fail_res = client.post(
                f"/api/webhooks/razorpay/{ctx_paid['school_id']}",
                content=late_fail_body,
                headers={
                    "X-Razorpay-Signature": _sign_razorpay_webhook(
                        late_fail_body, secret_paid
                    ),
                    "X-Razorpay-Event-Id": late_fail_event,
                },
            )
            assert late_fail_res.status_code == 200
            assert late_fail_res.json()["ignored_late_failure"] is True

            # 2) Expired order paid late after another partial payment clears part of the fee -> OVERPAYMENT_REFUND_NEEDED
            old_order = client.post(
                "/api/payments/orders",
                headers=ctx_late["headers"],
                json={"fee_id": ctx_late["fee_id"], "amount": 1000},
            )
            assert old_order.status_code == 200
            old_gw_order = old_order.json()["gateway_order_id"]

            # Simulate order expiring before another payment clears ₹400 of the ₹1000 fee
            with Session(engine) as session:
                saved = session.get(PaymentOrder, old_order.json()["id"])
                assert saved is not None
                saved.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
                saved.status = "EXPIRED"
                session.add(saved)
                session.commit()

            assert (
                client.post(
                    "/api/payments/",
                    headers={**ctx_late["headers"], "Idempotency-Key": "late-partial-400"},
                    json={
                        "amount": 400,
                        "fee_id": ctx_late["fee_id"],
                        "student_id": ctx_late["student_id"],
                    },
                ).status_code
                == 200
            )

            late_cap_body = json.dumps(
                {
                    "event": "payment.captured",
                    "created_at": now_ts,
                    "payload": {
                        "payment": {
                            "entity": {
                                "id": f"pay_over_{uuid4().hex[:8]}",
                                "order_id": old_gw_order,
                                "amount": 100000,
                                "currency": "INR",
                                "status": "captured",
                            }
                        }
                    },
                }
            ).encode("utf-8")
            late_cap_res = client.post(
                f"/api/webhooks/razorpay/{ctx_late['school_id']}",
                content=late_cap_body,
                headers={
                    "X-Razorpay-Signature": _sign_razorpay_webhook(
                        late_cap_body, secret_late
                    ),
                    "X-Razorpay-Event-Id": f"evt_over_{uuid4().hex[:8]}",
                },
            )
            assert late_cap_res.status_code == 200
            assert late_cap_res.json()["payment_status"] == "OVERPAYMENT_REFUND_NEEDED"

        with Session(engine) as session:
            paid_fee = session.get(FeeObligation, ctx_paid["fee_id"])
            paid_order = session.get(PaymentOrder, ok_order.json()["id"])
            late_evt = session.exec(
                select(WebhookEvent).where(WebhookEvent.event_id == late_fail_event)
            ).first()
            assert paid_fee is not None and paid_fee.fee_status == "paid"
            assert paid_order is not None and paid_order.status == "PAID"
            assert late_evt is not None and late_evt.status == "IGNORED_LATE_FAILURE"

            late_fee = session.get(FeeObligation, ctx_late["fee_id"])
            late_order = session.get(PaymentOrder, old_order.json()["id"])
            over_payments = session.exec(
                select(Payment).where(
                    Payment.fee_id == ctx_late["fee_id"],
                    Payment.status == "OVERPAYMENT_REFUND_NEEDED",
                )
            ).all()
            assert late_fee is not None and late_fee.fee_status == "partially_paid"
            assert late_order is not None and late_order.status == "OVERPAYMENT_REFUND_NEEDED"
            assert len(over_payments) == 1
    finally:
        _cleanup_payment_fixture(ctx_paid)
        _cleanup_payment_fixture(ctx_late)


def test_reconcile_stuck_orders_settles_captured_and_expires_unpaid(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.adapters.payment_gateway import GatewayPaymentSnapshot
    from app.services.payment_reconciliation import reconcile_stuck_orders

    _stub_create_order(monkeypatch)
    ctx_captured = _setup_parent_with_fee(fee_amount=1000)
    ctx_unpaid = _setup_parent_with_fee(fee_amount=1000)
    try:
        with TestClient(app) as client:
            res_cap = client.post(
                "/api/payments/orders",
                headers=ctx_captured["headers"],
                json={"fee_id": ctx_captured["fee_id"]},
            )
            res_unpaid = client.post(
                "/api/payments/orders",
                headers=ctx_unpaid["headers"],
                json={"fee_id": ctx_unpaid["fee_id"]},
            )
            assert res_cap.status_code == 200 and res_unpaid.status_code == 200
            cap_order_id = res_cap.json()["id"]
            cap_gw_order = res_cap.json()["gateway_order_id"]
            unpaid_order_id = res_unpaid.json()["id"]
            unpaid_gw_order = res_unpaid.json()["gateway_order_id"]

        old_created = datetime.now(timezone.utc) - timedelta(minutes=30)
        old_expired = datetime.now(timezone.utc) - timedelta(minutes=10)
        with Session(engine) as session:
            for oid in (cap_order_id, unpaid_order_id):
                order = session.get(PaymentOrder, oid)
                assert order is not None
                order.created_at = old_created
                order.expires_at = old_expired
                session.add(order)
            session.commit()

        def fake_fetch_order_payments(provider: str, gw_order_id: str):
            if gw_order_id == cap_gw_order:
                return [
                    GatewayPaymentSnapshot(
                        gateway_provider=provider,
                        gateway_order_id=cap_gw_order,
                        gateway_payment_id=f"pay_rec_{uuid4().hex[:8]}",
                        amount_inr=1000,
                        currency="INR",
                        status="captured",
                    )
                ]
            return []

        monkeypatch.setattr(
            "app.services.payment_reconciliation.fetch_order_payments",
            fake_fetch_order_payments,
        )

        with Session(engine) as session:
            cap_summary = reconcile_stuck_orders(
                session, school_id=ctx_captured["school_id"]
            )
            unpaid_summary = reconcile_stuck_orders(
                session, school_id=ctx_unpaid["school_id"]
            )
            assert cap_summary == {"checked": 1, "settled": 1, "expired": 0, "errors": 0}
            assert unpaid_summary == {"checked": 1, "settled": 0, "expired": 1, "errors": 0}

            cap_order = session.get(PaymentOrder, cap_order_id)
            cap_fee = session.get(FeeObligation, ctx_captured["fee_id"])
            unpaid_order = session.get(PaymentOrder, unpaid_order_id)
            assert cap_order is not None and cap_order.status == "PAID"
            assert cap_fee is not None and cap_fee.fee_status == "paid"
            assert unpaid_order is not None and unpaid_order.status == "EXPIRED"
    finally:
        _cleanup_payment_fixture(ctx_captured)
        _cleanup_payment_fixture(ctx_unpaid)


def test_audit_log_and_admin_payment_reversal_recalculates_fee_status(monkeypatch):
    _stub_create_order(monkeypatch)
    ctx = _setup_parent_with_fee(fee_amount=1000)
    other_ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    try:
        with Session(engine) as session:
            admin = User(
                email=f"audit-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            other_admin = User(
                email=f"audit-other-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=other_ctx["school_id"],
            )
            session.add_all([admin, other_admin])
            session.commit()
            admin_email = admin.email
            other_admin_email = other_admin.email

        admin_token = create_access_token({"sub": admin_email, "role": "admin"})
        other_admin_token = create_access_token(
            {"sub": other_admin_email, "role": "admin"}
        )
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        other_admin_headers = {"Authorization": f"Bearer {other_admin_token}"}

        with TestClient(app) as client:
            # Two partial payments (400 + 600) bring fee to paid
            p1_res = client.post(
                "/api/payments/",
                headers={
                    **admin_headers,
                    "X-Request-ID": "req-pay-1",
                    "Idempotency-Key": f"audit-pay-1-{suffix}",
                },
                json={
                    "amount": 400,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            p2_res = client.post(
                "/api/payments/",
                headers={
                    **admin_headers,
                    "X-Request-ID": "req-pay-2",
                    "Idempotency-Key": f"audit-pay-2-{suffix}",
                },
                json={
                    "amount": 600,
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                },
            )
            assert p1_res.status_code == 200 and p2_res.status_code == 200
            p1_id = p1_res.json()["id"]
            p2_id = p2_res.json()["id"]

            # Parent denied reversal (403) and cross-school admin denied (404)
            assert (
                client.post(
                    f"/api/payments/{p2_id}/reverse",
                    headers=ctx["headers"],
                    json={"reason": "Parent should not reverse"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/payments/{p2_id}/reverse",
                    headers=other_admin_headers,
                    json={"reason": "Cross school attempt"},
                ).status_code
                == 404
            )

            # Same-school admin reverses ₹600 -> fee_status moves paid -> partially_paid
            rev2 = client.post(
                f"/api/payments/{p2_id}/reverse",
                headers={**admin_headers, "X-Request-ID": "req-rev-2"},
                json={"status": "REVERSED", "reason": "Cheque bounced"},
            )
            assert rev2.status_code == 200
            assert rev2.json()["status"] == "REVERSED"

            # Reversing same payment again is rejected (409)
            assert (
                client.post(
                    f"/api/payments/{p2_id}/reverse",
                    headers=admin_headers,
                    json={"reason": "Duplicate reversal"},
                ).status_code
                == 409
            )

            with Session(engine) as session:
                fee = session.get(FeeObligation, ctx["fee_id"])
                assert fee is not None and fee.fee_status == "partially_paid"

            # Same-school admin reverses remaining ₹400 -> fee_status moves partially_paid -> pending
            rev1 = client.post(
                f"/api/payments/{p1_id}/reverse",
                headers=admin_headers,
                json={"status": "REFUNDED", "reason": "Duplicate cash receipt"},
            )
            assert rev1.status_code == 200
            assert rev1.json()["status"] == "REFUNDED"

            # Admin fee PATCH writes fee.updated audit log
            patch_res = client.patch(
                f"/api/fees/{ctx['fee_id']}",
                headers={**admin_headers, "X-Request-ID": "req-fee-patch"},
                json={"fee_amount": 1200},
            )
            assert patch_res.status_code == 200

        with Session(engine) as session:
            fee = session.get(FeeObligation, ctx["fee_id"])
            assert fee is not None
            assert fee.fee_status == "pending"
            assert fee.fee_amount == 1200

            logs = session.exec(
                select(AuditLog)
                .where(AuditLog.school_id == ctx["school_id"])
                .order_by(col(AuditLog.id))
            ).all()
            actions = [log.action for log in logs]
            assert actions == [
                "payment.created",
                "payment.created",
                "payment.reversed",
                "payment.reversed",
                "fee.updated",
            ]
            assert logs[0].request_id == "req-pay-1"
            assert logs[2].after_json is not None
            assert logs[2].after_json["reason"] == "Cheque bounced"
            assert logs[4].before_json is not None
            assert logs[4].after_json is not None
            assert logs[4].before_json["fee_amount"] == 1000
            assert logs[4].after_json["fee_amount"] == 1200
    finally:
        _cleanup_payment_fixture(ctx)
        _cleanup_payment_fixture(other_ctx)


def test_reversed_gateway_order_blocks_new_settlement_and_preserves_status_on_replay(
    monkeypatch,
):
    from datetime import datetime, timezone
    import json
    from app.adapters.payment_gateway import GatewayPaymentSnapshot

    _stub_create_order(monkeypatch)
    ctx = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    secret = f"whsec_rev_{suffix}"
    gw_pay_1 = f"pay_rev1_{suffix}"
    gw_pay_2 = f"pay_rev2_{suffix}"
    try:
        with Session(engine) as session:
            school = session.get(School, ctx["school_id"])
            assert school is not None
            school.webhook_secret = secret
            session.add(school)
            admin = User(
                email=f"rev-gw-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx["school_id"],
            )
            session.add(admin)
            session.commit()
            admin_email = admin.email

        admin_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin_email, 'role': 'admin'})}"
        }
        with TestClient(app) as client:
            order_res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert order_res.status_code == 200
            order_id = order_res.json()["id"]
            gw_order_id = order_res.json()["gateway_order_id"]

            def build_webhook(pay_id: str, evt_id: str):
                raw = json.dumps(
                    {
                        "event": "payment.captured",
                        "created_at": int(datetime.now(timezone.utc).timestamp()),
                        "payload": {
                            "payment": {
                                "entity": {
                                    "id": pay_id,
                                    "order_id": gw_order_id,
                                    "amount": 100000,
                                    "currency": "INR",
                                    "status": "captured",
                                }
                            }
                        },
                    }
                ).encode("utf-8")
                return raw, {
                    "X-Razorpay-Signature": _sign_razorpay_webhook(raw, secret),
                    "X-Razorpay-Event-Id": evt_id,
                }

            raw1, hdr1 = build_webhook(gw_pay_1, f"evt_1_{suffix}")
            settle_res = client.post(
                f"/api/webhooks/razorpay/{ctx['school_id']}", content=raw1, headers=hdr1
            )
            assert settle_res.status_code == 200
            payment_id = settle_res.json()["payment_id"]

            rev_res = client.post(
                f"/api/payments/{payment_id}/reverse",
                headers=admin_headers,
                json={"status": "REVERSED", "reason": "Bank chargeback"},
            )
            assert rev_res.status_code == 200

            # Replaying the reversed gateway_payment_id under a new event_id must NOT flip order back to PAID
            raw1_replay, hdr1_replay = build_webhook(gw_pay_1, f"evt_1r_{suffix}")
            replay_res = client.post(
                f"/api/webhooks/razorpay/{ctx['school_id']}",
                content=raw1_replay,
                headers=hdr1_replay,
            )
            assert replay_res.status_code == 200
            assert replay_res.json()["duplicate"] is True

            # Attempting to settle a different gateway_payment_id onto the REVERSED order must fail (409)
            monkeypatch.setattr(
                "app.routes.payments.fetch_gateway_payment",
                lambda provider, pid: GatewayPaymentSnapshot(
                    gateway_provider=provider,
                    gateway_order_id=gw_order_id,
                    gateway_payment_id=pid,
                    amount_inr=1000,
                    currency="INR",
                    status="captured",
                ),
            )
            conflicting = client.post(
                f"/api/payments/orders/{order_id}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": gw_pay_2},
            )
            assert conflicting.status_code == 409

        with Session(engine) as session:
            order = session.get(PaymentOrder, order_id)
            fee = session.get(FeeObligation, ctx["fee_id"])
            assert order is not None and order.status == "REVERSED"
            assert fee is not None and fee.fee_status == "pending"
    finally:
        _cleanup_payment_fixture(ctx)


def test_db_commit_rollback_and_gateway_timeout_leave_no_partial_state(monkeypatch):
    ctx = _setup_parent_with_fee(fee_amount=1000)
    monkeypatch.setenv("ALLOW_SIMULATED_PAYMENTS", "true")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_key")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", "rzp_test_secret")
    _stub_create_order(monkeypatch)

    orig_commit = Session.commit

    def _fail_payment_commit(self: Session):
        if any(isinstance(obj, AuditLog) for obj in self.new):
            raise RuntimeError("Simulated DB commit failure")
        return orig_commit(self)

    try:
        with TestClient(app) as client:
            # 1) DB commit failure after session.flush() rolls back Payment, FeeObligation, AuditLog, and Idempotency.
            monkeypatch.setattr(Session, "commit", _fail_payment_commit)
            pay_res = client.post(
                "/api/payments/",
                headers={**ctx["headers"], "Idempotency-Key": f"rollback-{uuid4().hex[:8]}"},
                json={
                    "fee_id": ctx["fee_id"],
                    "student_id": ctx["student_id"],
                    "amount": 1000,
                },
            )
            assert pay_res.status_code == 500
            monkeypatch.setattr(Session, "commit", orig_commit)

            with Session(engine) as session:
                assert (
                    session.exec(
                        select(Payment).where(Payment.school_id == ctx["school_id"])
                    ).all()
                    == []
                )
                assert (
                    session.exec(
                        select(AuditLog).where(AuditLog.school_id == ctx["school_id"])
                    ).all()
                    == []
                )
                assert (
                    session.exec(
                        select(PaymentIdempotency).where(
                            PaymentIdempotency.school_id == ctx["school_id"]
                        )
                    ).all()
                    == []
                )
                fee = session.get(FeeObligation, ctx["fee_id"])
                assert fee is not None and fee.fee_status == "pending"

            # 2) External gateway timeout during verify_payment_order returns 502 and leaves order non-PAID.
            order_res = client.post(
                "/api/payments/orders",
                headers=ctx["headers"],
                json={"fee_id": ctx["fee_id"]},
            )
            assert order_res.status_code == 200
            order_id = order_res.json()["id"]

            def _raise_gateway_timeout(*_args, **_kwargs):
                raise TimeoutError("Simulated Razorpay timeout")

            monkeypatch.setattr(
                "app.adapters.payment_gateway.urllib.request.urlopen",
                _raise_gateway_timeout,
            )
            verify_res = client.post(
                f"/api/payments/orders/{order_id}/verify",
                headers=ctx["headers"],
                json={"gateway_payment_id": f"pay_timeout_{uuid4().hex[:8]}"},
            )
            assert verify_res.status_code == 502

            with Session(engine) as session:
                order = session.get(PaymentOrder, order_id)
                fee = session.get(FeeObligation, ctx["fee_id"])
                assert order is not None and order.status == "CREATED"
                assert fee is not None and fee.fee_status == "pending"
                assert (
                    session.exec(
                        select(Payment).where(Payment.school_id == ctx["school_id"])
                    ).all()
                    == []
                )
                assert (
                    session.exec(
                        select(AuditLog).where(AuditLog.school_id == ctx["school_id"])
                    ).all()
                    == []
                )
    finally:
        _cleanup_payment_fixture(ctx)


def test_admin_reconcile_endpoint_is_tenant_scoped_and_admin_only(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.adapters.payment_gateway import GatewayPaymentSnapshot
    from app.main import _run_reconcile_pass

    _stub_create_order(monkeypatch)
    ctx_a = _setup_parent_with_fee(fee_amount=1000)
    ctx_b = _setup_parent_with_fee(fee_amount=1000)
    suffix = uuid4().hex[:8]
    try:
        with Session(engine) as session:
            admin_a = User(
                email=f"reconcile-admin-{suffix}@example.com",
                hashed_password=hash_password("StrongPass1"),
                role="admin",
                school_id=ctx_a["school_id"],
            )
            session.add(admin_a)
            session.commit()
            admin_email = admin_a.email

        admin_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin_email, 'role': 'admin'})}"
        }

        with TestClient(app) as client:
            res_a = client.post(
                "/api/payments/orders",
                headers=ctx_a["headers"],
                json={"fee_id": ctx_a["fee_id"]},
            )
            res_b = client.post(
                "/api/payments/orders",
                headers=ctx_b["headers"],
                json={"fee_id": ctx_b["fee_id"]},
            )
            assert res_a.status_code == 200 and res_b.status_code == 200
            order_a_id = res_a.json()["id"]
            gw_order_a = res_a.json()["gateway_order_id"]
            order_b_id = res_b.json()["id"]
            gw_order_b = res_b.json()["gateway_order_id"]

            stale_created = datetime.now(timezone.utc) - timedelta(minutes=5)
            with Session(engine) as session:
                for oid in (order_a_id, order_b_id):
                    order = session.get(PaymentOrder, oid)
                    assert order is not None
                    order.created_at = stale_created
                    session.add(order)
                session.commit()

            def fake_fetch_order_payments(provider: str, gw_order_id: str):
                if gw_order_id in {gw_order_a, gw_order_b}:
                    return [
                        GatewayPaymentSnapshot(
                            gateway_provider=provider,
                            gateway_order_id=gw_order_id,
                            gateway_payment_id=f"pay_wire_{gw_order_id[-8:]}",
                            amount_inr=1000,
                            currency="INR",
                            status="captured",
                        )
                    ]
                return []

            monkeypatch.setattr(
                "app.services.payment_reconciliation.fetch_order_payments",
                fake_fetch_order_payments,
            )

            # Parents cannot trigger school reconciliation.
            assert (
                client.post(
                    "/api/payments/orders/reconcile", headers=ctx_a["headers"]
                ).status_code
                == 403
            )

            # Admin endpoint reconciles only School A's stuck order, leaving School B untouched.
            rec_res = client.post(
                "/api/payments/orders/reconcile", headers=admin_headers
            )
            assert rec_res.status_code == 200
            assert rec_res.json() == {
                "checked": 1,
                "settled": 1,
                "expired": 0,
                "errors": 0,
            }

            with Session(engine) as session:
                order_a = session.get(PaymentOrder, order_a_id)
                fee_a = session.get(FeeObligation, ctx_a["fee_id"])
                order_b = session.get(PaymentOrder, order_b_id)
                fee_b = session.get(FeeObligation, ctx_b["fee_id"])
                assert order_a is not None and order_a.status == "PAID"
                assert fee_a is not None and fee_a.fee_status == "paid"
                assert order_b is not None and order_b.status == "CREATED"
                assert fee_b is not None and fee_b.fee_status == "pending"

            # Background loop helper reconciles School B across tenants safely.
            bg_summary = _run_reconcile_pass()
            assert bg_summary["settled"] >= 1

            with Session(engine) as session:
                order_b = session.get(PaymentOrder, order_b_id)
                fee_b = session.get(FeeObligation, ctx_b["fee_id"])
                assert order_b is not None and order_b.status == "PAID"
                assert fee_b is not None and fee_b.fee_status == "paid"
    finally:
        _cleanup_payment_fixture(ctx_a)
        _cleanup_payment_fixture(ctx_b)


def test_reconcile_stuck_orders_isolates_db_error_during_expiry(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy.exc import OperationalError
    from app.services.payment_reconciliation import reconcile_stuck_orders

    ctx = _setup_parent_with_fee(fee_amount=1000)
    try:
        old_created = datetime.now(timezone.utc) - timedelta(minutes=30)
        old_expired = datetime.now(timezone.utc) - timedelta(minutes=10)
        with Session(engine) as session:
            fee_two = FeeObligation(
                student_id=ctx["student_id"],
                school_id=ctx["school_id"],
                fee_amount=1000,
                month="February",
                academic_year=2026,
                fee_type="tuition",
                fee_status="pending",
            )
            session.add(fee_two)
            session.flush()
            assert fee_two.id is not None

            order_one = PaymentOrder(
                school_id=ctx["school_id"],
                fee_id=ctx["fee_id"],
                user_id=ctx["user_id"],
                expected_amount=1000,
                gateway_order_id=f"order_gw_{uuid4().hex[:12]}",
                status="CREATED",
                created_at=old_created,
                expires_at=old_expired,
            )
            order_two = PaymentOrder(
                school_id=ctx["school_id"],
                fee_id=fee_two.id,
                user_id=ctx["user_id"],
                expected_amount=1000,
                gateway_order_id=f"order_gw_{uuid4().hex[:12]}",
                status="CREATED",
                created_at=old_created + timedelta(seconds=1),
                expires_at=old_expired,
            )
            session.add(order_one)
            session.add(order_two)
            session.commit()
            session.refresh(order_one)
            session.refresh(order_two)
            assert order_one.id is not None and order_two.id is not None
            order_one_id = order_one.id
            order_two_id = order_two.id

        monkeypatch.setattr(
            "app.services.payment_reconciliation.fetch_order_payments",
            lambda _provider, _gw_id: [],
        )

        orig_commit = Session.commit
        commit_calls = 0

        def flaky_commit(self):
            nonlocal commit_calls
            commit_calls += 1
            if commit_calls == 1:
                raise OperationalError(
                    "UPDATE paymentorder", {}, Exception("simulated expire failure")
                )
            return orig_commit(self)

        with Session(engine) as session:
            monkeypatch.setattr(Session, "commit", flaky_commit)
            summary = reconcile_stuck_orders(session, school_id=ctx["school_id"])
            monkeypatch.undo()

        assert summary == {"checked": 2, "settled": 0, "expired": 1, "errors": 1}

        with Session(engine) as session:
            refreshed_one = session.get(PaymentOrder, order_one_id)
            refreshed_two = session.get(PaymentOrder, order_two_id)
            assert refreshed_one is not None and refreshed_one.status == "CREATED"
            assert refreshed_two is not None and refreshed_two.status == "EXPIRED"
    finally:
        _cleanup_payment_fixture(ctx)
