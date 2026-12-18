from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from app.database import engine
from app.main import app
from app.models.audit_log import AuditLog
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_order import PaymentOrder
from app.models.phone_otp import PhoneOTP
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.security import create_access_token, protect_otp
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select


def test_db_constraints_enforce_student_parent_user_and_otp_integrity():
    suffix = uuid4().hex
    phone = f"+917{int(suffix[:9], 16) % 1_000_000_000:09d}"

    with Session(engine) as session:
        school = School(name=f"Integrity test {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None

        parent = ParentBlueprint(
            name=f"Parent {suffix}",
            phone=phone,
            school_id=school.id,
        )
        user = User(
            email=f"integrity-{suffix}@example.com",
            hashed_password="not-used",
            role="parent",
            school_id=school.id,
        )
        session.add_all([parent, user])
        session.commit()
        session.refresh(parent)
        session.refresh(user)
        assert parent.id is not None and user.id is not None

        user.parent_id = parent.id
        student = StudentBlueprint(
            student_name=f"Student {suffix}",
            phone=phone,
            grade="1",
            tuition_fee=1000,
            transport_fee=0,
            parent_id=parent.id,
            school_id=school.id,
        )
        otp = PhoneOTP(
            user_id=user.id,
            phone=phone,
            otp_hash=protect_otp("123456", phone),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        session.add_all([user, student, otp])
        session.commit()
        session.refresh(student)
        session.refresh(otp)
        assert student.id is not None and otp.id is not None

        school_id = school.id
        parent_id = parent.id
        user_id = user.id
        student_id = student.id
        otp_id = otp.id

    try:
        with Session(engine) as session:
            # Negative/zero tuition_fee and negative transport_fee must fail in Postgres.
            session.add(
                StudentBlueprint(
                    student_name="Zero Tuition",
                    phone=phone,
                    grade="1",
                    tuition_fee=0,
                    school_id=school_id,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            session.add(
                StudentBlueprint(
                    student_name="Negative Transport",
                    phone=phone,
                    grade="1",
                    tuition_fee=1000,
                    transport_fee=-1,
                    school_id=school_id,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            # Duplicate (school_id, phone) parent must fail in Postgres.
            session.add(
                ParentBlueprint(
                    name="Duplicate Phone",
                    phone=phone,
                    school_id=school_id,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            # RESTRICT FKs block deleting parent with children or user with OTP.
            saved_parent = session.get(ParentBlueprint, parent_id)
            assert saved_parent is not None
            session.delete(saved_parent)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            saved_user = session.get(User, user_id)
            assert saved_user is not None
            session.delete(saved_user)
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        with Session(engine) as session:
            saved_otp = session.get(PhoneOTP, otp_id)
            if saved_otp is not None:
                session.delete(saved_otp)
            saved_student = session.get(StudentBlueprint, student_id)
            if saved_student is not None:
                session.delete(saved_student)
            session.flush()

            saved_user = session.get(User, user_id)
            if saved_user is not None:
                session.delete(saved_user)
            session.flush()

            saved_parent = session.get(ParentBlueprint, parent_id)
            if saved_parent is not None:
                session.delete(saved_parent)
            session.flush()

            saved_school = session.get(School, school_id)
            if saved_school is not None:
                session.delete(saved_school)
            session.commit()


def test_archive_deletion_locks_and_extra_forbid_rules():
    suffix = uuid4().hex
    phone_active = f"+918{int(suffix[:9], 16) % 1_000_000_000:09d}"
    phone_archived = f"+919{int(suffix[9:18], 16) % 1_000_000_000:09d}"
    otp_code = "654321"

    with Session(engine) as session:
        school = School(name=f"Archive policy {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None

        admin = User(
            email=f"archive-admin-{suffix}@example.com",
            hashed_password="not-used",
            role="admin",
            school_id=school.id,
        )
        linked_parent = ParentBlueprint(
            name=f"Linked Parent {suffix}",
            phone=phone_active,
            school_id=school.id,
        )
        archived_parent = ParentBlueprint(
            name=f"Archived Parent {suffix}",
            phone=phone_archived,
            school_id=school.id,
        )
        session.add_all([admin, linked_parent, archived_parent])
        session.commit()
        session.refresh(admin)
        session.refresh(linked_parent)
        session.refresh(archived_parent)
        assert linked_parent.id is not None and archived_parent.id is not None

        linked_parent_user = User(
            email=f"linked-user-{suffix}@example.com",
            hashed_password="not-used",
            role="parent",
            parent_id=linked_parent.id,
            school_id=school.id,
        )
        unlinked_user = User(
            email=f"unlinked-otp-{suffix}@example.com",
            hashed_password="not-used",
            role="parent",
            parent_id=None,
            school_id=school.id,
        )
        active_student = StudentBlueprint(
            student_name=f"Active {suffix}",
            phone=phone_active,
            grade="3",
            tuition_fee=1000,
            school_id=school.id,
        )
        archived_student = StudentBlueprint(
            student_name=f"Archived {suffix}",
            phone=phone_archived,
            grade="3",
            tuition_fee=1000,
            school_id=school.id,
        )
        session.add_all(
            [linked_parent_user, unlinked_user, active_student, archived_student]
        )
        session.commit()
        session.refresh(unlinked_user)
        session.refresh(linked_parent_user)
        session.refresh(active_student)
        session.refresh(archived_student)
        assert unlinked_user.id is not None

        otp = PhoneOTP(
            user_id=unlinked_user.id,
            phone=phone_archived,
            otp_hash=protect_otp(otp_code, phone_archived),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
        )
        session.add(otp)
        session.commit()
        session.refresh(otp)

        school_id = school.id
        admin_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email})}"
        }
        unlinked_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': unlinked_user.email})}"
        }
        linked_parent_id = linked_parent.id
        archived_parent_id = archived_parent.id
        active_student_id = active_student.id
        archived_student_id = archived_student.id
        user_ids = [admin.id, linked_parent_user.id, unlinked_user.id]
        otp_id = otp.id

    try:
        with TestClient(app) as client:
            # Extra unknown keys fail with 422 on updates.
            assert (
                client.patch(
                    f"/api/students/{active_student_id}",
                    headers=admin_headers,
                    json={"unknown_field": 1},
                ).status_code
                == 422
            )
            assert (
                client.patch(
                    f"/api/parents/{linked_parent_id}",
                    headers=admin_headers,
                    json={"school_id": school_id},
                ).status_code
                == 422
            )

            # Parent linked to a User (with zero students) cannot be hard-deleted.
            assert (
                client.delete(
                    f"/api/parents/{linked_parent_id}", headers=admin_headers
                ).status_code
                == 409
            )

            # Archive student -> skipped by assign_fees & blocked by POST /api/fees/.
            archive_student_res = client.patch(
                f"/api/students/{archived_student_id}",
                headers=admin_headers,
                json={"is_active": False},
            )
            assert archive_student_res.status_code == 200
            assert archive_student_res.json()["is_active"] is False

            assign_res = client.post(
                "/api/fees/assign",
                headers=admin_headers,
                json={
                    "target_class": "3",
                    "target_month": "April",
                    "assign_fees": 1000,
                    "academic_year": 2027,
                },
            )
            assert assign_res.status_code == 200
            assert assign_res.json()["count"] == 1

            assert (
                client.post(
                    "/api/fees/",
                    headers=admin_headers,
                    json={
                        "student_id": archived_student_id,
                        "fee_amount": 1000,
                        "month": "May",
                        "academic_year": 2027,
                        "fee_type": "tuition",
                    },
                ).status_code
                == 409
            )

            # Archive parent -> blocked from new student link and phone OTP link.
            archive_parent_res = client.patch(
                f"/api/parents/{archived_parent_id}",
                headers=admin_headers,
                json={"is_active": False},
            )
            assert archive_parent_res.status_code == 200
            assert archive_parent_res.json()["is_active"] is False

            assert (
                client.post(
                    "/api/students/",
                    headers=admin_headers,
                    json={
                        "student_name": "Blocked Child",
                        "phone": phone_archived,
                        "grade": "3",
                        "tuition_fee": 1000,
                        "parent_id": archived_parent_id,
                    },
                ).status_code
                == 409
            )
            assert (
                client.post(
                    "/api/auth/phone/verify-otp",
                    headers=unlinked_headers,
                    json={"phone": phone_archived, "otp_code": otp_code},
                ).status_code
                == 400
            )

            # Verify archive audit entries and delete clean records with audit trail.
            with Session(engine) as session:
                archive_actions = {
                    row.action
                    for row in session.exec(
                        select(AuditLog).where(AuditLog.school_id == school_id)
                    ).all()
                }
            assert "student.archived" in archive_actions
            assert "parent.archived" in archive_actions

            # Delete clean fee (for active student) and unlinked archived parent -> audited.
            with Session(engine) as session:
                active_fee = session.exec(
                    select(FeeObligation).where(
                        FeeObligation.student_id == active_student_id
                    )
                ).first()
                assert active_fee is not None and active_fee.id is not None
                active_fee_id = active_fee.id

            assert (
                client.delete(
                    f"/api/fees/{active_fee_id}", headers=admin_headers
                ).status_code
                == 200
            )
            assert (
                client.delete(
                    f"/api/students/{active_student_id}", headers=admin_headers
                ).status_code
                == 200
            )
            assert (
                client.delete(
                    f"/api/parents/{archived_parent_id}", headers=admin_headers
                ).status_code
                == 200
            )

            with Session(engine) as session:
                delete_actions = [
                    row.action
                    for row in session.exec(
                        select(AuditLog).where(AuditLog.school_id == school_id)
                    ).all()
                ]
            assert "fee.deleted" in delete_actions
            assert "student.deleted" in delete_actions
            assert "parent.deleted" in delete_actions
    finally:
        with Session(engine) as session:
            for audit in session.exec(
                select(AuditLog).where(AuditLog.school_id == school_id)
            ).all():
                session.delete(audit)
            session.flush()

            fees = session.exec(
                select(FeeObligation).where(FeeObligation.school_id == school_id)
            ).all()
            for fee in fees:
                session.delete(fee)
            session.flush()

            saved_otp = session.get(PhoneOTP, otp_id)
            if saved_otp is not None:
                session.delete(saved_otp)
            for sid in (active_student_id, archived_student_id):
                s = session.get(StudentBlueprint, sid)
                if s is not None:
                    session.delete(s)
            session.flush()

            for uid in user_ids:
                u = session.get(User, uid)
                if u is not None:
                    session.delete(u)
            session.flush()

            for pid in (linked_parent_id, archived_parent_id):
                p = session.get(ParentBlueprint, pid)
                if p is not None:
                    session.delete(p)
            session.flush()

            saved_school = session.get(School, school_id)
            if saved_school is not None:
                session.delete(saved_school)
            session.commit()


def test_historical_safety_preserves_financial_history_and_blocks_races():
    suffix = uuid4().hex
    phone = f"+916{int(suffix[:9], 16) % 1_000_000_000:09d}"

    with Session(engine) as session:
        school = School(name=f"Historical safety {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None

        admin = User(
            email=f"hist-admin-{suffix}@example.com",
            hashed_password="not-used",
            role="admin",
            school_id=school.id,
        )
        parent = ParentBlueprint(
            name=f"Hist Parent {suffix}",
            phone=phone,
            school_id=school.id,
        )
        session.add_all([admin, parent])
        session.commit()
        session.refresh(admin)
        session.refresh(parent)
        assert parent.id is not None

        parent_user = User(
            email=f"hist-parent-{suffix}@example.com",
            hashed_password="not-used",
            role="parent",
            parent_id=parent.id,
            school_id=school.id,
        )
        student = StudentBlueprint(
            student_name=f"Hist Student {suffix}",
            phone=phone,
            grade="4",
            tuition_fee=2500,
            parent_id=parent.id,
            school_id=school.id,
        )
        clean_student = StudentBlueprint(
            student_name=f"Clean Student {suffix}",
            phone=phone,
            grade="4",
            tuition_fee=2500,
            school_id=school.id,
        )
        session.add_all([parent_user, student, clean_student])
        session.commit()
        session.refresh(parent_user)
        session.refresh(student)
        session.refresh(clean_student)
        assert student.id is not None and clean_student.id is not None

        fee = FeeObligation(
            student_id=student.id,
            school_id=school.id,
            fee_amount=2500,
            month="March",
            academic_year=2027,
            fee_type="tuition",
            fee_status="paid",
        )
        order_only_fee = FeeObligation(
            student_id=student.id,
            school_id=school.id,
            fee_amount=1500,
            month="April",
            academic_year=2027,
            fee_type="tuition",
            fee_status="pending",
        )
        session.add_all([fee, order_only_fee])
        session.commit()
        session.refresh(fee)
        session.refresh(order_only_fee)
        assert fee.id is not None and order_only_fee.id is not None

        payment = Payment(
            amount=2500,
            date_time="2027-03-05T10:00:00Z",
            fee_id=fee.id,
            student_id=student.id,
            school_id=school.id,
            status="SUCCESS",
        )
        now = datetime.now(timezone.utc)
        order = PaymentOrder(
            school_id=school.id,
            fee_id=order_only_fee.id,
            user_id=parent_user.id,
            expected_amount=1500,
            currency="INR",
            gateway_provider="razorpay",
            gateway_order_id=f"order_guard_{suffix[:12]}",
            status="EXPIRED",
            created_at=now - timedelta(minutes=20),
            expires_at=now - timedelta(minutes=5),
        )
        session.add_all([payment, order])
        session.commit()
        session.refresh(payment)
        session.refresh(order)
        assert payment.id is not None and order.id is not None

        school_id = school.id
        parent_id = parent.id
        student_id = student.id
        clean_student_id = clean_student.id
        fee_id = fee.id
        order_only_fee_id = order_only_fee.id
        payment_id = payment.id
        order_id = order.id
        user_ids = [admin.id, parent_user.id]
        admin_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email})}"
        }
        parent_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': parent_user.email})}"
        }

    try:
        with TestClient(app) as client:
            # Paid student and parent with children cannot be deleted (409).
            assert (
                client.delete(
                    f"/api/students/{student_id}", headers=admin_headers
                ).status_code
                == 409
            )
            assert (
                client.delete(
                    f"/api/parents/{parent_id}", headers=admin_headers
                ).status_code
                == 409
            )
            assert (
                client.delete(
                    f"/api/fees/{order_only_fee_id}", headers=admin_headers
                ).status_code
                == 409
            )

            # Invalid foreign key fails safely via API (404).
            assert (
                client.post(
                    "/api/students/",
                    headers=admin_headers,
                    json={
                        "student_name": "Bad FK",
                        "phone": phone,
                        "grade": "4",
                        "tuition_fee": 1000,
                        "parent_id": 99999999,
                    },
                ).status_code
                == 404
            )

            # Archive student -> fee & payment history stay intact for admin and parent.
            assert (
                client.patch(
                    f"/api/students/{student_id}",
                    headers=admin_headers,
                    json={"is_active": False},
                ).status_code
                == 200
            )
            for headers in (admin_headers, parent_headers):
                student_res = client.get(
                    f"/api/students/{student_id}", headers=headers
                )
                assert student_res.status_code == 200
                assert student_res.json()["is_active"] is False

                fees_res = client.get(
                    f"/api/students/student/{student_id}", headers=headers
                )
                assert fees_res.status_code == 200
                assert {f["id"] for f in fees_res.json()} == {fee_id, order_only_fee_id}

                pays_res = client.get(
                    f"/api/payments/student/{student_id}", headers=headers
                )
                assert pays_res.status_code == 200
                assert [p["id"] for p in pays_res.json()] == [payment_id]

            # Concurrent delete on same unreferenced student: one 200, one 404, zero 500s.
            barrier = Barrier(2)

            def _delete_clean_student() -> int:
                barrier.wait(timeout=5)
                return client.delete(
                    f"/api/students/{clean_student_id}", headers=admin_headers
                ).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(_delete_clean_student)
                second = pool.submit(_delete_clean_student)
                statuses = sorted([first.result(), second.result()])
            assert statuses == [200, 404]

        # Direct DB invalid FK and paid payment stay protected by Postgres.
        with Session(engine) as session:
            session.add(
                StudentBlueprint(
                    student_name="Orphan School",
                    phone=phone,
                    grade="4",
                    tuition_fee=1000,
                    school_id=99999999,
                )
            )
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            assert session.get(Payment, payment_id) is not None
    finally:
        with Session(engine) as session:
            for audit in session.exec(
                select(AuditLog).where(AuditLog.school_id == school_id)
            ).all():
                session.delete(audit)
            session.flush()

            for model, row_id in (
                (PaymentOrder, order_id),
                (Payment, payment_id),
                (FeeObligation, fee_id),
                (FeeObligation, order_only_fee_id),
                (StudentBlueprint, student_id),
                (StudentBlueprint, clean_student_id),
            ):
                row = session.get(model, row_id)
                if row is not None:
                    session.delete(row)
            session.flush()

            for uid in user_ids:
                u = session.get(User, uid)
                if u is not None:
                    session.delete(u)
            session.flush()

            p = session.get(ParentBlueprint, parent_id)
            if p is not None:
                session.delete(p)
            session.flush()

            s = session.get(School, school_id)
            if s is not None:
                session.delete(s)
            session.commit()


def test_student_class_promotion_preserves_history_and_updates_bulk_billing():
    suffix = uuid4().hex[:8]
    phone_base = int(suffix, 16) % 1_000_000_000
    phones = [f"+917{(phone_base + i) % 1_000_000_000:09d}" for i in range(4)]

    school_id: int | None = None
    admin_id: int | None = None
    student_ids: list[int] = []
    payment_id: int | None = None

    with Session(engine) as session:
        school = School(name=f"Promotion School {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        school_id = school.id

        admin = User(
            email=f"promote-admin-{suffix}@example.com",
            hashed_password="not-used",
            role="admin",
            school_id=school_id,
        )
        promoted = StudentBlueprint(
            student_name="Promoted Student",
            phone=phones[0],
            grade="4",
            tuition_fee=2000,
            transport_fee=0,
            school_id=school_id,
        )
        class4_active = StudentBlueprint(
            student_name="Class4 Stayer",
            phone=phones[1],
            grade="4",
            tuition_fee=2000,
            transport_fee=0,
            school_id=school_id,
        )
        class4_archived = StudentBlueprint(
            student_name="Class4 Archived",
            phone=phones[2],
            grade="4",
            tuition_fee=2000,
            transport_fee=0,
            is_active=False,
            school_id=school_id,
        )
        class5_active = StudentBlueprint(
            student_name="Class5 Peer",
            phone=phones[3],
            grade="5",
            tuition_fee=2500,
            transport_fee=0,
            school_id=school_id,
        )
        session.add_all(
            [admin, promoted, class4_active, class4_archived, class5_active]
        )
        session.commit()
        for row in (admin, promoted, class4_active, class4_archived, class5_active):
            session.refresh(row)
        assert (
            admin.id is not None
            and promoted.id is not None
            and class4_active.id is not None
            and class4_archived.id is not None
            and class5_active.id is not None
        )
        admin_id = admin.id
        promoted_id = promoted.id
        class4_active_id = class4_active.id
        class4_archived_id = class4_archived.id
        class5_active_id = class5_active.id
        student_ids = [promoted_id, class4_active_id, class4_archived_id, class5_active_id]
        admin_headers = {
            "Authorization": f"Bearer {create_access_token({'sub': admin.email})}"
        }

    try:
        with TestClient(app) as client:
            # Assign March fees to Class 4 (only active Class 4 students get billed).
            march_res = client.post(
                "/api/fees/assign",
                headers=admin_headers,
                json={
                    "target_class": "4",
                    "target_month": "March",
                    "assign_fees": 2000,
                    "academic_year": 2027,
                },
            )
            assert march_res.status_code == 200
            assert march_res.json()["count"] == 2

            promoted_fees = client.get(
                f"/api/students/student/{promoted_id}", headers=admin_headers
            )
            assert promoted_fees.status_code == 200
            assert len(promoted_fees.json()) == 1
            march_fee_id = promoted_fees.json()[0]["id"]

        with Session(engine) as session:
            march_fee = session.get(FeeObligation, march_fee_id)
            assert march_fee is not None
            march_fee.fee_status = "paid"
            payment = Payment(
                amount=2000,
                date_time="2027-03-05T10:00:00Z",
                fee_id=march_fee_id,
                student_id=promoted_id,
                school_id=school_id,
                status="SUCCESS",
            )
            session.add(march_fee)
            session.add(payment)
            session.commit()
            session.refresh(payment)
            assert payment.id is not None
            payment_id = payment.id

        with TestClient(app) as client:
            # Promote student from Class 4 to Class 5.
            promote_res = client.patch(
                f"/api/students/{promoted_id}",
                headers=admin_headers,
                json={"grade": "5"},
            )
            assert promote_res.status_code == 200
            assert promote_res.json()["grade"] == "5"

            # Same-month Class 5 assign blocks double-billing the promoted student (409).
            same_month_res = client.post(
                "/api/fees/assign",
                headers=admin_headers,
                json={
                    "target_class": "5",
                    "target_month": "March",
                    "assign_fees": 2500,
                    "academic_year": 2027,
                },
            )
            assert same_month_res.status_code == 409

            # Next-month Class 4 assign bills only the remaining active Class 4 stayer.
            april_c4 = client.post(
                "/api/fees/assign",
                headers=admin_headers,
                json={
                    "target_class": "4",
                    "target_month": "April",
                    "assign_fees": 2000,
                    "academic_year": 2027,
                },
            )
            assert april_c4.status_code == 200
            assert april_c4.json()["count"] == 1

            # Next-month Class 5 assign bills both Class 5 peer and newly promoted student.
            april_c5 = client.post(
                "/api/fees/assign",
                headers=admin_headers,
                json={
                    "target_class": "5",
                    "target_month": "April",
                    "assign_fees": 2500,
                    "academic_year": 2027,
                },
            )
            assert april_c5.status_code == 200
            assert april_c5.json()["count"] == 2

            # Past Class 4 fee & payment remain intact alongside the new Class 5 fee.
            history_fees = client.get(
                f"/api/students/student/{promoted_id}", headers=admin_headers
            )
            assert history_fees.status_code == 200
            months_amounts = {
                (f["month"], f["fee_amount"], f["fee_status"])
                for f in history_fees.json()
            }
            assert months_amounts == {
                ("March", 2000, "paid"),
                ("April", 2500, "pending"),
            }

            history_payments = client.get(
                f"/api/payments/student/{promoted_id}", headers=admin_headers
            )
            assert history_payments.status_code == 200
            assert [p["id"] for p in history_payments.json()] == [payment_id]

            archived_fees = client.get(
                f"/api/students/student/{class4_archived_id}", headers=admin_headers
            )
            assert archived_fees.status_code == 200
            assert archived_fees.json() == []

            c4_stayer_fees = client.get(
                f"/api/students/student/{class4_active_id}", headers=admin_headers
            )
            assert c4_stayer_fees.status_code == 200
            assert [f["month"] for f in c4_stayer_fees.json()] == ["March", "April"]

            c5_peer_fees = client.get(
                f"/api/students/student/{class5_active_id}", headers=admin_headers
            )
            assert c5_peer_fees.status_code == 200
            assert [f["month"] for f in c5_peer_fees.json()] == ["April"]
    finally:
        with Session(engine) as session:
            if payment_id is not None:
                p = session.get(Payment, payment_id)
                if p is not None:
                    session.delete(p)
                session.flush()
            if school_id is not None:
                for fee in session.exec(
                    select(FeeObligation).where(
                        col(FeeObligation.school_id) == school_id
                    )
                ).all():
                    session.delete(fee)
                session.flush()
            for sid in student_ids:
                st = session.get(StudentBlueprint, sid)
                if st is not None:
                    session.delete(st)
            session.flush()
            if admin_id is not None:
                u = session.get(User, admin_id)
                if u is not None:
                    session.delete(u)
                session.flush()
            if school_id is not None:
                sc = session.get(School, school_id)
                if sc is not None:
                    session.delete(sc)
            session.commit()
