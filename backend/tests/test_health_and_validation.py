from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlmodel import Session, select

from app.database import create_db_and_tables, engine, get_session
from app.main import app
from app.models.audit_log import AuditLog
from app.models.email_otp import OTP
from app.models.fee import AssignFeesPayload, FeeCreate, FeeObligation, FeeUpdate
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.pending_registration import PendingRegistration
from app.models.phone_otp import PhoneOTP
from app.models.rate_limit import RateLimitEvent
from app.models.revoked_token import RevokedToken
from app.models.school import School
from app.rate_limiter import WINDOW_SECONDS
from app.routes import auth
from app.models.student import StudentBlueprint, StudentCreate, StudentUpdate
from app.models.user import User
from app.security import create_access_token, hash_password
from scripts.cleanup_expired_otps import cleanup_expired_records


def test_health_check_reports_database_ready():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["service"] == "FeeEase API"
    assert "checked_at" in body


def test_health_check_returns_503_when_database_fails():
    class FailingSession:
        def execute(self, _statement):
            raise RuntimeError("DB down")

    def override_session():
        yield FailingSession()

    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app) as client:
            response = client.get("/health")
    finally:
        app.dependency_overrides.pop(get_session, None)

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "error"
    assert body["database"] == "unavailable"


def test_fee_payloads_reject_zero_or_negative_amounts():
    with pytest.raises(ValidationError):
        FeeCreate(
            student_id=1,
            fee_amount=0,
            month="April",
            academic_year=2026,
            fee_type="tuition",
        )

    with pytest.raises(ValidationError):
        FeeCreate(
            student_id=1,
            fee_amount=-500,
            month="April",
            academic_year=2026,
            fee_type="tuition",
        )

    with pytest.raises(ValidationError):
        FeeUpdate(fee_amount=0)

    optional_update = FeeUpdate(fee_amount=None, fee_status="paid")
    assert optional_update.fee_amount is None

    with pytest.raises(ValidationError):
        AssignFeesPayload(
            target_class="5A",
            target_month="April",
            assign_fees=0,
            academic_year=2026,
        )

    create_db_and_tables()
    with Session(engine) as session:
        existing_admin = session.exec(
            select(User).where(User.email == "fee-validation-admin@example.com")
        ).first()
        if existing_admin is not None:
            existing_school_id = existing_admin.school_id
            session.delete(existing_admin)
            session.flush()
            if existing_school_id is not None:
                existing_school = session.get(School, existing_school_id)
                if existing_school is not None:
                    session.delete(existing_school)
            session.commit()

        school = School(name="Validation Test School")
        session.add(school)
        session.commit()
        session.refresh(school)

        admin = User(
            email="fee-validation-admin@example.com",
            hashed_password=hash_password("password123"),
            role="admin",
            school_id=school.id,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)

        admin_id = admin.id
        school_id = school.id
        token = create_access_token({"sub": admin.email, "role": admin.role})
        try:
            with TestClient(app) as client:
                headers = {"Authorization": f"Bearer {token}"}
                create_res = client.post(
                    "/api/fees/",
                    json={
                        "student_id": 1,
                        "fee_amount": 0,
                        "month": "April",
                        "academic_year": 2026,
                        "fee_type": "tuition",
                    },
                    headers=headers,
                )
                patch_res = client.patch(
                    "/api/fees/1",
                    json={"fee_amount": -10},
                    headers=headers,
                )
                assign_res = client.post(
                    "/api/fees/assign",
                    json={
                        "target_class": "5A",
                        "target_month": "April",
                        "assign_fees": -1,
                        "academic_year": 2026,
                    },
                    headers=headers,
                )

            assert create_res.status_code == 422
            assert patch_res.status_code == 422
            assert assign_res.status_code == 422
        finally:
            saved_admin = session.get(User, admin_id)
            if saved_admin is not None:
                session.delete(saved_admin)
                session.flush()
            saved_school = session.get(School, school_id)
            if saved_school is not None:
                session.delete(saved_school)
            session.commit()


def test_cleanup_expired_otps_deletes_used_and_unused_expired_records():
    create_db_and_tables()
    now = datetime.now(timezone.utc)
    expired_at = now - timedelta(minutes=10)
    active_at = now + timedelta(minutes=10)

    with Session(engine) as session:
        user = User(
            email="cleanup-test-user@example.com",
            hashed_password=hash_password("password123"),
            role="parent",
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        assert user.id is not None

        expired_used_email = OTP(
            email="cleanup-used@example.com",
            otp_hash="hash-1",
            expires_at=expired_at,
            is_used=True,
            created_at=expired_at - timedelta(minutes=5),
        )
        expired_unused_email = OTP(
            email="cleanup-unused@example.com",
            otp_hash="hash-2",
            expires_at=expired_at,
            is_used=False,
            created_at=expired_at - timedelta(minutes=5),
        )
        active_email = OTP(
            email="cleanup-active@example.com",
            otp_hash="hash-3",
            expires_at=active_at,
            is_used=False,
            created_at=now,
        )

        expired_used_phone = PhoneOTP(
            user_id=user.id,
            phone="+923001112201",
            otp_hash="hash-4",
            expires_at=expired_at,
            is_used=True,
        )
        expired_unused_phone = PhoneOTP(
            user_id=user.id,
            phone="+923001112202",
            otp_hash="hash-5",
            expires_at=expired_at,
            is_used=False,
        )
        active_phone = PhoneOTP(
            user_id=user.id,
            phone="+923001112203",
            otp_hash="hash-6",
            expires_at=active_at,
            is_used=False,
        )

        expired_pending = PendingRegistration(
            email="cleanup-expired-pending@example.com",
            hashed_password=hash_password("password123"),
            expires_at=expired_at,
        )
        active_pending = PendingRegistration(
            email="cleanup-active-pending@example.com",
            hashed_password=hash_password("password123"),
            expires_at=active_at,
        )
        expired_revoked = RevokedToken(
            jti=f"expired-jti-{uuid4().hex[:8]}",
            expires_at=expired_at,
        )
        active_revoked = RevokedToken(
            jti=f"active-jti-{uuid4().hex[:8]}",
            expires_at=active_at,
        )
        expired_rate_limit = RateLimitEvent(
            ip_address="198.51.100.1",
            created_at=now - timedelta(seconds=WINDOW_SECONDS + 5),
        )
        active_rate_limit = RateLimitEvent(
            ip_address="198.51.100.2",
            created_at=now - timedelta(seconds=30),
        )

        session.add_all(
            [
                expired_used_email,
                expired_unused_email,
                active_email,
                expired_used_phone,
                expired_unused_phone,
                active_phone,
                expired_pending,
                active_pending,
                expired_revoked,
                active_revoked,
                expired_rate_limit,
                active_rate_limit,
            ]
        )
        session.commit()
        for row in (
            expired_used_email,
            expired_unused_email,
            active_email,
            expired_used_phone,
            expired_unused_phone,
            active_phone,
            expired_pending,
            active_pending,
            expired_revoked,
            active_revoked,
            expired_rate_limit,
            active_rate_limit,
        ):
            session.refresh(row)

        expired_used_email_id = expired_used_email.id
        expired_unused_email_id = expired_unused_email.id
        active_email_id = active_email.id
        expired_used_phone_id = expired_used_phone.id
        expired_unused_phone_id = expired_unused_phone.id
        active_phone_id = active_phone.id
        expired_pending_id = expired_pending.id
        active_pending_id = active_pending.id
        expired_revoked_id = expired_revoked.id
        active_revoked_id = active_revoked.id
        expired_rate_limit_id = expired_rate_limit.id
        active_rate_limit_id = active_rate_limit.id
        test_user_id = user.id

        try:
            counts = cleanup_expired_records(session, now=now)
            session.expire_all()
            assert counts["email_otp"] >= 2
            assert counts["phone_otp"] >= 2
            assert counts["pending_registration"] >= 1
            assert counts["revoked_token"] >= 1
            assert counts["rate_limit"] >= 1

            assert session.get(OTP, expired_used_email_id) is None
            assert session.get(OTP, expired_unused_email_id) is None
            assert session.get(OTP, active_email_id) is not None

            assert session.get(PhoneOTP, expired_used_phone_id) is None
            assert session.get(PhoneOTP, expired_unused_phone_id) is None
            assert session.get(PhoneOTP, active_phone_id) is not None

            assert session.get(PendingRegistration, expired_pending_id) is None
            assert session.get(PendingRegistration, active_pending_id) is not None

            assert session.get(RevokedToken, expired_revoked_id) is None
            assert session.get(RevokedToken, active_revoked_id) is not None

            assert session.get(RateLimitEvent, expired_rate_limit_id) is None
            assert session.get(RateLimitEvent, active_rate_limit_id) is not None
        finally:
            for model, row_id in (
                (OTP, active_email_id),
                (PhoneOTP, active_phone_id),
                (PendingRegistration, active_pending_id),
                (RevokedToken, active_revoked_id),
                (RateLimitEvent, active_rate_limit_id),
            ):
                existing = session.get(model, row_id)
                if existing is not None:
                    session.delete(existing)
            existing_user = session.get(User, test_user_id)
            if existing_user is not None:
                session.delete(existing_user)
            session.commit()


def test_parent_update_normalizes_phone_and_blocks_duplicates():
    create_db_and_tables()
    suffix = uuid4().hex[:6]
    tail = f"{int(suffix, 16) % 1_000_000:06d}"
    phone_a = f"+9191{tail}11"
    phone_b_raw = f"092{tail}22"
    phone_b_norm = f"+9192{tail}22"

    school_id: int | None = None
    admin_id: int | None = None
    parent_ids: list[int] = []

    with Session(engine) as session:
        school = School(name=f"Parent Validation School {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        school_id = school.id

        admin = User(
            email=f"parent-val-admin-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="admin",
            school_id=school_id,
        )
        p1 = ParentBlueprint(name="Parent One", phone=phone_a, school_id=school_id)
        p2 = ParentBlueprint(
            name="Parent Two", phone=f"+9193{tail}33", school_id=school_id
        )
        session.add_all([admin, p1, p2])
        session.commit()
        for row in (admin, p1, p2):
            session.refresh(row)
        assert admin.id is not None and p1.id is not None and p2.id is not None
        admin_id = admin.id
        p1_id, p2_id = p1.id, p2.id
        parent_ids.extend([p1_id, p2_id])
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
        }

    try:
        with TestClient(app) as client:
            ok_patch = client.patch(
                f"/api/parents/{p2_id}",
                headers=headers,
                json={"phone": phone_b_raw},
            )
            assert ok_patch.status_code == 200
            assert ok_patch.json()["phone"] == phone_b_norm

            dup_patch = client.patch(
                f"/api/parents/{p2_id}",
                headers=headers,
                json={"phone": phone_a},
            )
            assert dup_patch.status_code == 409

            bad_patch = client.patch(
                f"/api/parents/{p2_id}",
                headers=headers,
                json={"phone": "123"},
            )
            assert bad_patch.status_code == 400
    finally:
        with Session(engine) as session:
            for pid in parent_ids:
                p = session.get(ParentBlueprint, pid)
                if p is not None:
                    session.delete(p)
            if admin_id is not None:
                a = session.get(User, admin_id)
                if a is not None:
                    session.delete(a)
            session.flush()
            if school_id is not None:
                s = session.get(School, school_id)
                if s is not None:
                    session.delete(s)
            session.commit()


def test_student_payloads_validate_fees_and_normalize_phone():
    with pytest.raises(ValidationError):
        StudentCreate(
            student_name="Zero Fee",
            phone="+919876543210",
            grade="5",
            tuition_fee=0,
        )
    with pytest.raises(ValidationError):
        StudentCreate(
            student_name="Negative Transport",
            phone="+919876543210",
            grade="5",
            tuition_fee=1000,
            transport_fee=-50,
        )
    with pytest.raises(ValidationError):
        StudentUpdate(tuition_fee=-10)
    with pytest.raises(ValidationError):
        StudentUpdate(transport_fee=-1)

    create_db_and_tables()
    suffix = uuid4().hex[:6]
    tail = f"{int(suffix, 16) % 1_000_000:06d}"
    school_id: int | None = None
    admin_id: int | None = None
    created_student_id: int | None = None

    with Session(engine) as session:
        school = School(name=f"Student Validation School {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        school_id = school.id

        admin = User(
            email=f"student-val-admin-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="admin",
            school_id=school_id,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
        assert admin.id is not None
        admin_id = admin.id
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
        }

    try:
        with TestClient(app) as client:
            bad_phone = client.post(
                "/api/students/",
                headers=headers,
                json={
                    "student_name": "Bad Phone",
                    "phone": "123",
                    "grade": "5",
                    "tuition_fee": 1200,
                },
            )
            assert bad_phone.status_code == 400

            ok_create = client.post(
                "/api/students/",
                headers=headers,
                json={
                    "student_name": "Valid Phone",
                    "phone": f"094{tail}44",
                    "grade": "5",
                    "tuition_fee": 1200,
                },
            )
            assert ok_create.status_code == 200
            created_student_id = ok_create.json()["id"]
            assert ok_create.json()["phone"] == f"+9194{tail}44"

            ok_patch = client.patch(
                f"/api/students/{created_student_id}",
                headers=headers,
                json={"phone": f"95{tail}55"},
            )
            assert ok_patch.status_code == 200
            assert ok_patch.json()["phone"] == f"+9195{tail}55"
    finally:
        with Session(engine) as session:
            if school_id is not None:
                # student.created audit rows reference the admin actor (FK RESTRICT),
                # so test audit rows must go before the admin user is deleted.
                for row in session.exec(
                    select(AuditLog).where(AuditLog.school_id == school_id)
                ).all():
                    session.delete(row)
                session.flush()
            if created_student_id is not None:
                st = session.get(StudentBlueprint, created_student_id)
                if st is not None:
                    session.delete(st)
            if admin_id is not None:
                a = session.get(User, admin_id)
                if a is not None:
                    session.delete(a)
            session.flush()
            if school_id is not None:
                s = session.get(School, school_id)
                if s is not None:
                    session.delete(s)
            session.commit()


def test_delete_student_and_fee_return_409_when_referenced():
    create_db_and_tables()
    suffix = uuid4().hex[:6]
    tail = f"{int(suffix, 16) % 1_000_000:06d}"
    school_id: int | None = None
    admin_id: int | None = None
    student_id: int | None = None
    fee_id: int | None = None
    payment_id: int | None = None

    with Session(engine) as session:
        school = School(name=f"Delete Guard School {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        school_id = school.id

        admin = User(
            email=f"delete-guard-admin-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="admin",
            school_id=school_id,
        )
        student = StudentBlueprint(
            student_name="Guarded Student",
            phone=f"+9196{tail}66",
            grade="5",
            tuition_fee=1500,
            school_id=school_id,
        )
        session.add_all([admin, student])
        session.commit()
        session.refresh(admin)
        session.refresh(student)
        assert admin.id is not None and student.id is not None
        admin_id = admin.id
        student_id = student.id

        fee = FeeObligation(
            student_id=student_id,
            school_id=school_id,
            fee_amount=1500,
            month="May",
            academic_year=2026,
            fee_type="tuition",
            fee_status="paid",
        )
        session.add(fee)
        session.commit()
        session.refresh(fee)
        assert fee.id is not None
        fee_id = fee.id

        payment = Payment(
            amount=1500,
            date_time="2026-05-01T00:00:00Z",
            fee_id=fee_id,
            student_id=student_id,
            school_id=school_id,
            status="SUCCESS",
        )
        session.add(payment)
        session.commit()
        session.refresh(payment)
        assert payment.id is not None
        payment_id = payment.id

        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
        }

    try:
        with TestClient(app) as client:
            assert (
                client.delete(f"/api/students/{student_id}", headers=headers).status_code
                == 409
            )
            assert (
                client.delete(f"/api/fees/{fee_id}", headers=headers).status_code == 409
            )

            with Session(engine) as session:
                saved_payment = session.get(Payment, payment_id)
                if saved_payment is not None:
                    session.delete(saved_payment)
                    session.commit()
                payment_id = None

            assert (
                client.delete(f"/api/fees/{fee_id}", headers=headers).status_code == 200
            )
            fee_id = None
            assert (
                client.delete(f"/api/students/{student_id}", headers=headers).status_code
                == 200
            )
            student_id = None
    finally:
        with Session(engine) as session:
            if school_id is not None:
                for row in session.exec(
                    select(AuditLog).where(AuditLog.school_id == school_id)
                ).all():
                    session.delete(row)
                session.flush()
            for model, row_id in (
                (Payment, payment_id),
                (FeeObligation, fee_id),
                (StudentBlueprint, student_id),
                (User, admin_id),
            ):
                if row_id is not None:
                    row = session.get(model, row_id)
                    if row is not None:
                        session.delete(row)
            session.flush()
            if school_id is not None:
                s = session.get(School, school_id)
                if s is not None:
                    session.delete(s)
            session.commit()


def test_blank_text_null_patch_and_assign_case_guards():
    create_db_and_tables()
    suffix = uuid4().hex[:8]
    school_id: int | None = None
    admin_id: int | None = None
    parent_id: int | None = None
    student_id: int | None = None
    fee_id: int | None = None

    with Session(engine) as session:
        school = School(name=f"Validation Guards School {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        school_id = school.id

        admin = User(
            email=f"guards-admin-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="admin",
            school_id=school_id,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
        assert admin.id is not None
        admin_id = admin.id
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email, 'role': 'admin'})}"
        }

    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/parents/",
                    headers=headers,
                    json={"name": "   ", "phone": "9876543210"},
                ).status_code
                == 400
            )
            parent_res = client.post(
                "/api/parents/",
                headers=headers,
                json={"name": "  Parent One  ", "phone": "9876543210"},
            )
            assert parent_res.status_code == 200
            parent_id = parent_res.json()["id"]
            assert parent_res.json()["name"] == "Parent One"

            assert (
                client.patch(
                    f"/api/parents/{parent_id}",
                    headers=headers,
                    json={"name": "   "},
                ).status_code
                == 400
            )
            assert (
                client.post(
                    "/api/students/",
                    headers=headers,
                    json={
                        "student_name": "   ",
                        "phone": "9876543211",
                        "grade": "Class 5",
                        "tuition_fee": 1200,
                        "parent_id": parent_id,
                    },
                ).status_code
                == 400
            )

            student_res = client.post(
                "/api/students/",
                headers=headers,
                json={
                    "student_name": "  Child One  ",
                    "phone": "9876543211",
                    "grade": "  Class 5  ",
                    "tuition_fee": 1200,
                    "parent_id": parent_id,
                },
            )
            assert student_res.status_code == 200
            student_id = student_res.json()["id"]
            assert student_res.json()["student_name"] == "Child One"
            assert student_res.json()["grade"] == "Class 5"

            assert (
                client.delete(f"/api/parents/{parent_id}", headers=headers).status_code
                == 409
            )

            null_student_patch = client.patch(
                f"/api/students/{student_id}",
                headers=headers,
                json={"student_name": None, "grade": None},
            )
            assert null_student_patch.status_code == 200
            assert null_student_patch.json()["student_name"] == "Child One"
            assert null_student_patch.json()["grade"] == "Class 5"

            assert (
                client.patch(
                    f"/api/students/{student_id}",
                    headers=headers,
                    json={"grade": "   "},
                ).status_code
                == 400
            )

            assign_res = client.post(
                "/api/fees/assign",
                headers=headers,
                json={
                    "target_class": " Class 5 ",
                    "target_month": " January ",
                    "assign_fees": 1500,
                    "academic_year": 2026,
                },
            )
            assert assign_res.status_code == 200

            dup_assign = client.post(
                "/api/fees/assign",
                headers=headers,
                json={
                    "target_class": "Class 5",
                    "target_month": "january",
                    "assign_fees": 1500,
                    "academic_year": 2026,
                },
            )
            assert dup_assign.status_code == 409

            with Session(engine) as session:
                fee = session.exec(
                    select(FeeObligation).where(
                        FeeObligation.student_id == student_id,
                        FeeObligation.school_id == school_id,
                    )
                ).first()
                assert fee is not None
                fee_id = fee.id
                assert fee.month == "January"

            null_fee_patch = client.patch(
                f"/api/fees/{fee_id}",
                headers=headers,
                json={"fee_amount": None, "month": None},
            )
            assert null_fee_patch.status_code == 200
            assert null_fee_patch.json()["fee_amount"] == 1500
            assert null_fee_patch.json()["month"] == "January"
    finally:
        with Session(engine) as session:
            if school_id is not None:
                for row in session.exec(
                    select(AuditLog).where(AuditLog.school_id == school_id)
                ).all():
                    session.delete(row)
                session.flush()
            for model, row_id in (
                (FeeObligation, fee_id),
                (StudentBlueprint, student_id),
                (ParentBlueprint, parent_id),
                (User, admin_id),
            ):
                if row_id is not None:
                    row = session.get(model, row_id)
                    if row is not None:
                        session.delete(row)
            session.flush()
            if school_id is not None:
                s = session.get(School, school_id)
                if s is not None:
                    session.delete(s)
            session.commit()


def test_auth_rejects_malformed_email_and_invalid_phone_with_400(monkeypatch):
    create_db_and_tables()
    suffix = uuid4().hex[:8]
    user_id: int | None = None
    monkeypatch.setattr(auth, "is_rate_limited", lambda _ip: False)

    with Session(engine) as session:
        user = User(
            email=f"phone-400-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="parent",
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        assert user.id is not None
        user_id = user.id
        headers = {
            "Authorization": f"Bearer {create_access_token({'sub': user.email, 'role': 'parent'})}"
        }

    try:
        with TestClient(app) as client:
            for bad_email in ("not-an-email", "   ", "bad @example.com"):
                reg_res = client.post(
                    "/api/auth/register",
                    json={"email": bad_email, "password": "StrongPass1"},
                )
                assert reg_res.status_code == 400

            send_res = client.post(
                "/api/auth/phone/send-otp",
                headers=headers,
                json={"phone": "123"},
            )
            assert send_res.status_code == 400

            verify_res = client.post(
                "/api/auth/phone/verify-otp",
                headers=headers,
                json={"phone": "not-a-phone", "otp_code": "123456"},
            )
            assert verify_res.status_code == 400
    finally:
        with Session(engine) as session:
            if user_id is not None:
                saved_user = session.get(User, user_id)
                if saved_user is not None:
                    session.delete(saved_user)
                session.commit()
