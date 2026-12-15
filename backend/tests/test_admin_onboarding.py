from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.database import engine
from app.main import app
from app.models.audit_log import AuditLog
from app.models.email_otp import OTP
from app.models.pending_registration import PendingRegistration
from app.models.rate_limit import RateLimitEvent
from app.models.school import School
from app.models.user import AdminCreate, User, UserRegister
from app.routes import auth
from app.security import create_access_token, require_admin


def test_public_signup_schemas_do_not_accept_privileged_fields():
    assert "role" not in UserRegister.model_fields
    assert "parent_id" not in UserRegister.model_fields
    assert "school_id" not in UserRegister.model_fields
    assert "role" not in AdminCreate.model_fields
    assert "school_id" not in AdminCreate.model_fields


def test_require_admin_blocks_parents_and_schoolless_admins():
    parent_user = SimpleNamespace(id=1, role="parent", school_id=1)
    with pytest.raises(HTTPException) as parent_exc:
        require_admin(parent_user)
    assert parent_exc.value.status_code == 403

    schoolless_admin = SimpleNamespace(id=2, role="admin", school_id=None)
    with pytest.raises(HTTPException) as schoolless_exc:
        require_admin(schoolless_admin)
    assert schoolless_exc.value.status_code == 403

    valid_admin = SimpleNamespace(id=3, role="admin", school_id=7)
    assert require_admin(valid_admin) is valid_admin


def test_controlled_admin_onboarding_privilege_boundaries(monkeypatch):
    suffix = uuid4().hex
    signup_email = f"PublicParent-{suffix}@example.com"
    normalized_signup_email = signup_email.strip().lower()
    new_admin_email = f"  NewAdmin-{suffix}@example.com  "
    normalized_new_admin_email = f"newadmin-{suffix}@example.com"

    school_a_id = None
    school_b_id = None
    admin_a_id = None
    schoolless_admin_id = None
    parent_user_id = None
    created_admin_id = None

    with Session(engine) as session:
        school_a = School(name=f"Onboarding School A {suffix}")
        school_b = School(name=f"Onboarding School B {suffix}")
        session.add_all([school_a, school_b])
        session.commit()
        session.refresh(school_a)
        session.refresh(school_b)
        school_a_id = school_a.id
        school_b_id = school_b.id

        admin_a = User(
            email=f"admin-a-{suffix}@example.com",
            hashed_password="not-used",
            role="admin",
            school_id=school_a_id,
        )
        schoolless_admin = User(
            email=f"admin-noschool-{suffix}@example.com",
            hashed_password="not-used",
            role="admin",
            school_id=None,
        )
        parent_user = User(
            email=f"parent-{suffix}@example.com",
            hashed_password="not-used",
            role="parent",
            school_id=school_a_id,
        )
        session.add_all([admin_a, schoolless_admin, parent_user])
        session.commit()
        session.refresh(admin_a)
        session.refresh(schoolless_admin)
        session.refresh(parent_user)
        admin_a_id = admin_a.id
        schoolless_admin_id = schoolless_admin.id
        parent_user_id = parent_user.id

        admin_a_token = create_access_token({"sub": admin_a.email})
        schoolless_token = create_access_token({"sub": schoolless_admin.email})
        parent_token = create_access_token({"sub": parent_user.email})

    monkeypatch.setattr(auth, "send_otp_email", lambda recipient_email, otp: None)

    try:
        with TestClient(app) as client:
            assert (
                client.post(
                    "/api/auth/register",
                    json={
                        "email": signup_email,
                        "password": "password123",
                        "role": "admin",
                        "school_id": school_b_id,
                    },
                ).status_code
                == 422
            )

            register_response = client.post(
                "/api/auth/register",
                json={
                    "email": signup_email,
                    "password": "password123",
                },
            )
            assert register_response.status_code == 200

            with Session(engine) as session:
                pending = session.exec(
                    select(PendingRegistration).where(
                        PendingRegistration.email == normalized_signup_email
                    )
                ).first()
                assert pending is not None
                assert pending.role == "parent"

            assert (
                client.post(
                    "/api/auth/admins",
                    headers={"Authorization": f"Bearer {parent_token}"},
                    json={"email": new_admin_email, "password": "password123"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/auth/admins",
                    headers={"Authorization": f"Bearer {schoolless_token}"},
                    json={"email": new_admin_email, "password": "password123"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/auth/admins",
                    headers={"Authorization": f"Bearer {admin_a_token}"},
                    json={
                        "email": new_admin_email,
                        "password": "password123",
                        "school_id": school_b_id,
                    },
                ).status_code
                == 422
            )

            created_response = client.post(
                "/api/auth/admins",
                headers={"Authorization": f"Bearer {admin_a_token}"},
                json={
                    "email": new_admin_email,
                    "password": "password123",
                },
            )
            assert created_response.status_code == 200
            body = created_response.json()
            created_admin_id = body["id"]
            assert body["email"] == normalized_new_admin_email
            assert body["role"] == "admin"
            assert body["school_id"] == school_a_id
            assert "hashed_password" not in body

            with Session(engine) as session:
                audit_rows = session.exec(
                    select(AuditLog).where(
                        AuditLog.school_id == school_a_id,
                        AuditLog.action == "admin.created",
                    )
                ).all()
                assert len(audit_rows) == 1
                assert audit_rows[0].entity_id == created_admin_id
    finally:
        with Session(engine) as session:
            for audit in session.exec(
                select(AuditLog).where(AuditLog.school_id == school_a_id)
            ).all():
                session.delete(audit)
            session.flush()
            for otp in session.exec(
                select(OTP).where(OTP.email == normalized_signup_email)
            ).all():
                session.delete(otp)
            for rate_event in session.exec(
                select(RateLimitEvent).where(RateLimitEvent.ip_address == "testclient")
            ).all():
                session.delete(rate_event)
            for pending in session.exec(
                select(PendingRegistration).where(
                    PendingRegistration.email == normalized_signup_email
                )
            ).all():
                session.delete(pending)
            session.flush()

            for user_id in (
                created_admin_id,
                admin_a_id,
                schoolless_admin_id,
                parent_user_id,
            ):
                if user_id is None:
                    continue
                user = session.get(User, user_id)
                if user is not None:
                    session.delete(user)
            session.flush()

            for school_id in (school_a_id, school_b_id):
                if school_id is None:
                    continue
                school = session.get(School, school_id)
                if school is not None:
                    session.delete(school)
            session.commit()
