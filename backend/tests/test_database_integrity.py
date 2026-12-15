from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.database import engine
from app.main import app
from app.models.audit_log import AuditLog
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.phone_otp import PhoneOTP
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.security import create_access_token, protect_otp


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
