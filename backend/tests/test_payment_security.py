from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.database import create_db_and_tables, engine
from app.main import app
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_idempotency import PaymentIdempotency
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.security import create_access_token, hash_password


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
            assert fee.fee_status == "pending"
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
