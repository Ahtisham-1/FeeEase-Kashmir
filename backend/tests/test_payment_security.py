from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from app.database import create_db_and_tables, engine
from app.main import app
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_idempotency import PaymentIdempotency
from app.models.payment_order import PaymentOrder
from app.models.rate_limit import RateLimitEvent
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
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
                return client.post("/api/payments/", headers=ctx["headers"], json=body)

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
                return client.post("/api/payments/", headers=ctx["headers"], json=body)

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
                    headers=ctx["headers"],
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
                headers=ctx["headers"],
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
                headers=ctx["headers"],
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
                headers=ctx["headers"],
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
                headers=ctx["headers"],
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
                headers=ctx["headers"],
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
                headers=ctx["headers"],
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
                    headers=ctx["headers"],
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
        with Session(engine) as session:
            for row in session.exec(
                select(Payment).where(Payment.school_id == ctx["school_id"])
            ).all():
                session.delete(row)
            session.flush()
            if admin_id is not None:
                admin_row = session.get(User, admin_id)
                if admin_row is not None:
                    session.delete(admin_row)
            session.commit()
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
                    headers=ctx["headers"],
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
        with Session(engine) as session:
            for row in session.exec(
                select(Payment).where(Payment.school_id == ctx["school_id"])
            ).all():
                session.delete(row)
            session.flush()
            if admin_id is not None:
                admin_row = session.get(User, admin_id)
                if admin_row is not None:
                    session.delete(admin_row)
            session.commit()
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
        with Session(engine) as session:
            for row in session.exec(
                select(Payment).where(Payment.school_id == ctx["school_id"])
            ).all():
                session.delete(row)
            session.flush()
            if admin_id is not None:
                admin_row = session.get(User, admin_id)
                if admin_row is not None:
                    session.delete(admin_row)
            session.commit()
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
                        headers=bad_headers,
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
                headers=ctx["headers"],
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
                    headers=ctx["headers"],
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
            for _ in range(PAYMENT_USER_LIMIT):
                res = client.post(
                    "/api/payments/",
                    headers=ctx["headers"],
                    json={
                        "amount": 1,
                        "fee_id": ctx["fee_id"],
                        "student_id": ctx["student_id"],
                    },
                )
                assert res.status_code == 200

            blocked = client.post(
                "/api/payments/",
                headers=ctx["headers"],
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
                headers=admin_headers,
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
        with Session(engine) as session:
            for row in session.exec(
                select(Payment).where(Payment.school_id == ctx["school_id"])
            ).all():
                session.delete(row)
            session.flush()
            if admin_id is not None:
                admin_row = session.get(User, admin_id)
                if admin_row is not None:
                    session.delete(admin_row)
            session.commit()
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


def test_concurrent_payment_order_creation_creates_only_one_active_order():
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
