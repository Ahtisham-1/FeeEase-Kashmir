from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.database import engine
from app.models.parent import ParentBlueprint
from app.models.phone_otp import PhoneOTP
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.security import protect_otp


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
