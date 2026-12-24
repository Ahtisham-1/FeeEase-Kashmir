"""Hardening tests: JWT tampering, unlinked-parent IDOR, inactive schools,
password boundaries, OTP reuse/lockout/cross-school binding, cross-school
admin access, and parent hitting admin-only endpoints.

Bug-finders: assertions encode the SECURE expected status from the code
(401 bad/foreign token, 403 unlinked/inactive/forbidden role, 404 foreign
school, 400 reused/expired OTP, 429 OTP lockout); a 200/500 here is a bug.
"""

import base64
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, col, delete, select

from app.database import create_db_and_tables, engine
from app.main import app
from app.models.audit_log import AuditLog
from app.models.email_otp import OTP
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_idempotency import PaymentIdempotency
from app.models.payment_order import PaymentOrder
from app.models.pending_registration import PendingRegistration
from app.models.phone_otp import PhoneOTP
from app.models.rate_limit import RateLimitEvent
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.routes import auth as auth_routes
from app.security import (
    ALGORITHM,
    JWT_AUDIENCE,
    JWT_ISSUER,
    SECRET_KEY,
    create_access_token,
    hash_password,
    protect_otp,
    validate_password_strength,
    verify_password,
)

_TEST_HASH = hash_password("StrongPass1")


# ---------------------------------------------------------------- helpers
def _phone(suffix: str, offset: int = 0) -> str:
    national = 9_000_000_000 + (int(suffix[:8], 16) % 99_000_000) + offset
    return f"+91{national:010d}"


def _ip(suffix: str) -> str:
    return f"198.51.100.{int(suffix[:2], 16) % 200 + 10}"


def _headers(email: str) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': email})}"}


def _school(session, name: str, is_active: bool = True) -> School:
    school = School(name=name, is_active=is_active)
    session.add(school)
    session.commit()
    session.refresh(school)
    return school


def _user(session, email, role, school_id, parent_id=None, hashed=None) -> User:
    user = User(
        email=email,
        hashed_password=hashed or _TEST_HASH,
        role=role,
        school_id=school_id,
        parent_id=parent_id,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _parent(session, name, phone, school_id) -> ParentBlueprint:
    parent = ParentBlueprint(name=name, phone=phone, school_id=school_id)
    session.add(parent)
    session.commit()
    session.refresh(parent)
    return parent


def _student(session, name, phone, school_id, parent_id=None, grade="1") -> StudentBlueprint:
    student = StudentBlueprint(
        student_name=name,
        phone=phone,
        grade=grade,
        tuition_fee=1000,
        parent_id=parent_id,
        school_id=school_id,
    )
    session.add(student)
    session.commit()
    session.refresh(student)
    return student


def _fee(session, student_id, school_id, month="January", amount=1000) -> FeeObligation:
    fee = FeeObligation(
        student_id=student_id,
        school_id=school_id,
        fee_amount=amount,
        month=month,
        academic_year=2026,
        fee_type="tuition",
    )
    session.add(fee)
    session.commit()
    session.refresh(fee)
    return fee


def _payment(session, fee_id, student_id, school_id, recorded_by=None) -> Payment:
    payment = Payment(
        amount=100,
        date_time=datetime.now(timezone.utc).isoformat(),
        fee_id=fee_id,
        student_id=student_id,
        school_id=school_id,
        status="SUCCESS",
        recorded_by_user_id=recorded_by,
    )
    session.add(payment)
    session.commit()
    session.refresh(payment)
    return payment


def _cleanup(*, school_ids=(), user_ids=(), parent_ids=(), emails=(), ips=()):
    with Session(engine) as session:
        for ip in ips:
            session.exec(
                delete(RateLimitEvent).where(col(RateLimitEvent.ip_address).contains(ip))
            )
        for email in emails:
            session.exec(delete(OTP).where(col(OTP.email) == email))
            session.exec(delete(PendingRegistration).where(col(PendingRegistration.email) == email))
        if school_ids:
            session.exec(delete(AuditLog).where(col(AuditLog.school_id).in_(list(school_ids))))
            session.exec(
                delete(PaymentIdempotency).where(col(PaymentIdempotency.school_id).in_(list(school_ids)))
            )
            session.exec(delete(PaymentOrder).where(col(PaymentOrder.school_id).in_(list(school_ids))))
            session.exec(delete(Payment).where(col(Payment.school_id).in_(list(school_ids))))
            session.exec(delete(FeeObligation).where(col(FeeObligation.school_id).in_(list(school_ids))))
            session.exec(
                delete(StudentBlueprint).where(col(StudentBlueprint.school_id).in_(list(school_ids)))
            )
        if user_ids:
            session.exec(delete(PhoneOTP).where(col(PhoneOTP.user_id).in_(list(user_ids))))
        # Users created by email-OTP success are found by email, not tracked id.
        user_stmt = select(User).where(col(User.id).in_(list(user_ids))) if user_ids else None
        tracked = list(session.exec(user_stmt).all()) if user_stmt is not None else []
        for email in emails:
            found = session.exec(select(User).where(User.email == email)).first()
            if found is not None:
                session.exec(delete(PhoneOTP).where(PhoneOTP.user_id == found.id))
                tracked.append(found)
        for user in tracked:
            session.delete(user)
        session.flush()
        if parent_ids:
            session.exec(
                delete(ParentBlueprint).where(col(ParentBlueprint.id).in_(list(parent_ids)))
            )
        if school_ids:
            session.exec(
                delete(ParentBlueprint).where(col(ParentBlueprint.school_id).in_(list(school_ids)))
            )
            session.flush()
            session.exec(delete(School).where(col(School.id).in_(list(school_ids))))
        session.commit()


def _b64url_decode(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# ------------------------------------------------------------------- JWT
def test_tampered_jwt_payload_alg_none_and_hs384_are_401():
    """Bug: payload-swap without resigning, alg=none, or HS384 confusion
    accepted (server must pin HS256 + signature + claims)."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids = [], []
    with Session(engine) as session:
        school = _school(session, f"JWT Tamper {suffix}")
        school_ids.append(school.id)
        attacker = _user(session, f"jwt-attacker-{suffix}@example.com", "admin", school.id)
        victim = _user(session, f"jwt-victim-{suffix}@example.com", "admin", school.id)
        user_ids += [attacker.id, victim.id]
        valid = create_access_token({"sub": attacker.email, "role": "admin"})

    # Payload swapped to victim, original signature kept.
    head, payload_seg, sig = valid.split(".")
    payload = json.loads(_b64url_decode(payload_seg))
    payload["sub"] = victim.email
    tampered = f"{head}.{_b64url_encode(json.dumps(payload).encode())}.{sig}"

    now = datetime.now(timezone.utc)
    base = {
        "sub": victim.email,
        "exp": now + timedelta(minutes=30),
        "jti": f"forged-{suffix}",
        "token_type": "access",
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
    }
    alg_none = jwt.encode(base, key="", algorithm="none")
    hs384 = jwt.encode(base, SECRET_KEY, algorithm="HS384")
    expired = jwt.encode(
        {**base, "exp": now - timedelta(minutes=5), "jti": f"exp-{suffix}"},
        SECRET_KEY,
        algorithm=ALGORITHM,
    )

    try:
        with TestClient(app) as client:
            assert client.get("/api/auth/me", headers=_headers(attacker.email)).status_code == 200
            for bad in (tampered, alg_none, hs384, expired, "abc.def"):
                res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"})
                assert res.status_code == 401, bad
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids)


def test_jwt_for_deleted_and_nonexistent_user_is_401():
    """Bug: token for a deleted/nonexistent sub still authenticates."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids = [], []
    ghost_email = f"ghost-{suffix}@example.com"
    with Session(engine) as session:
        school = _school(session, f"JWT Ghost {suffix}")
        school_ids.append(school.id)
        user = _user(session, f"soon-deleted-{suffix}@example.com", "admin", school.id)
        user_ids.append(user.id)
        deleted_id, deleted_email = user.id, user.email

    try:
        with TestClient(app) as client:
            assert client.get("/api/auth/me", headers=_headers(ghost_email)).status_code == 401
            assert client.get("/api/students/", headers=_headers(ghost_email)).status_code == 401
            assert client.get("/api/auth/me", headers=_headers(deleted_email)).status_code == 200
            with Session(engine) as session:
                row = session.get(User, deleted_id)
                if row is not None:
                    session.delete(row)
                    session.commit()
            assert client.get("/api/auth/me", headers=_headers(deleted_email)).status_code == 401
            assert client.get("/api/students/", headers=_headers(deleted_email)).status_code == 401
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids)


# --------------------------------------------------------- unlinked parent
def test_unlinked_parent_none_idor_blocked_everywhere():
    """Bug: parent_id=None matches student.parent_id=None (None==None IDOR)
    leaking student/fees/payments to any unlinked parent account."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids = [], []
    with Session(engine) as session:
        school = _school(session, f"Unlinked IDOR {suffix}")
        school_ids.append(school.id)
        admin = _user(session, f"unlinked-admin-{suffix}@example.com", "admin", school.id)
        parent_user = _user(session, f"unlinked-parent-{suffix}@example.com", "parent", school.id)
        student = _student(session, f"Unlinked Kid {suffix}", _phone(suffix), school.id)
        fee = _fee(session, student.id, school.id)
        _payment(session, fee.id, student.id, school.id, recorded_by=admin.id)
        user_ids += [admin.id, parent_user.id]
        ids = (student.id, fee.id)

    try:
        with TestClient(app) as client:
            h = _headers(parent_user.email)
            assert client.get(f"/api/students/{ids[0]}", headers=h).status_code == 403
            assert client.get(f"/api/students/student/{ids[0]}", headers=h).status_code == 403
            assert client.get(f"/api/fees/{ids[1]}", headers=h).status_code == 403
            assert client.get(f"/api/payments/student/{ids[0]}", headers=h).status_code == 403
            assert client.post("/api/payments/orders", headers=h, json={"fee_id": ids[1]}).status_code == 403
            for path in ("/api/students/", "/api/fees/", "/api/payments/"):
                res = client.get(path, headers=h)
                assert res.status_code == 200
                assert res.json()["total"] == 0, path
            # Positive control: fixture student really is readable by admin.
            assert (
                client.get(f"/api/students/{ids[0]}", headers=_headers(admin.email)).status_code
                == 200
            )
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids)


def test_linked_parent_cannot_read_sibling_or_other_school_student():
    """Bug: linked parent reads a sibling's (different parent_id) records,
    or a student in another school sharing their parent linkage."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids, parent_ids = [], [], []
    with Session(engine) as session:
        school_a = _school(session, f"Linked A {suffix}")
        school_b = _school(session, f"Linked B {suffix}")
        school_ids += [school_a.id, school_b.id]
        parent_a = _parent(session, f"Parent A {suffix}", _phone(suffix, 1), school_a.id)
        parent_a2 = _parent(session, f"Parent A2 {suffix}", _phone(suffix, 2), school_a.id)
        parent_b = _parent(session, f"Parent B {suffix}", _phone(suffix, 3), school_b.id)
        parent_ids += [parent_a.id, parent_a2.id, parent_b.id]
        parent_user = _user(
            session, f"linked-parent-{suffix}@example.com", "parent", school_a.id,
            parent_id=parent_a.id,
        )
        user_ids.append(parent_user.id)
        parent_email = parent_user.email
        own = _student(session, f"Own Kid {suffix}", _phone(suffix, 4), school_a.id, parent_a.id)
        sibling = _student(session, f"Sibling Kid {suffix}", _phone(suffix, 5), school_a.id, parent_a2.id)
        foreign = _student(session, f"Foreign Kid {suffix}", _phone(suffix, 6), school_b.id, parent_b.id)
        own_fee = _fee(session, own.id, school_a.id)
        sibling_fee = _fee(session, sibling.id, school_a.id, month="February")
        foreign_fee = _fee(session, foreign.id, school_b.id)
        ids = (own.id, sibling.id, foreign.id, own_fee.id, sibling_fee.id, foreign_fee.id)

    try:
        with TestClient(app) as client:
            h = _headers(parent_email)
            assert client.get(f"/api/students/{ids[0]}", headers=h).status_code == 200
            assert client.get(f"/api/students/{ids[1]}", headers=h).status_code == 403
            assert client.get(f"/api/students/student/{ids[1]}", headers=h).status_code == 403
            assert client.get(f"/api/fees/{ids[4]}", headers=h).status_code == 403
            assert client.get(f"/api/payments/student/{ids[1]}", headers=h).status_code == 403
            assert client.get(f"/api/students/{ids[2]}", headers=h).status_code == 404
            assert client.get(f"/api/students/student/{ids[2]}", headers=h).status_code == 404
            assert client.get(f"/api/fees/{ids[5]}", headers=h).status_code == 404
            assert client.get(f"/api/payments/student/{ids[2]}", headers=h).status_code == 404
            students = client.get("/api/students/", headers=h)
            assert [r["id"] for r in students.json()["data"]] == [ids[0]]
            fees = client.get("/api/fees/", headers=h)
            assert [r["id"] for r in fees.json()["data"]] == [ids[3]]
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids, parent_ids=parent_ids)


# --------------------------------------------------------- inactive school
def test_inactive_school_blocks_login_token_reads_and_payment_order():
    """Bug: deactivated school's admin can still log in / use an old token
    to read students or mint payment orders."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids, ips = [], [], [_ip(suffix)]
    with Session(engine) as session:
        school = _school(session, f"Inactive {suffix}", is_active=False)
        school_ids.append(school.id)
        admin = _user(session, f"inactive-admin-{suffix}@example.com", "admin", school.id)
        user_ids.append(admin.id)
        admin_email = admin.email
        student = _student(session, f"Inactive Kid {suffix}", _phone(suffix), school.id)
        fee = _fee(session, student.id, school.id)
        ids = (student.id, fee.id)

    def restore_ip(_req):
        return ips[0]

    # monkeypatch via explicit setattr/restore to keep this test standalone
    orig = auth_routes.get_client_ip
    auth_routes.get_client_ip = restore_ip
    try:
        with TestClient(app) as client:
            bad_login = client.post(
                "/api/auth/login",
                data={"username": admin_email, "password": "WrongPass1"},
            )
            assert bad_login.status_code == 401  # password first, no inactive leak
            ok_login = client.post(
                "/api/auth/login",
                data={"username": admin_email, "password": "StrongPass1"},
            )
            assert ok_login.status_code == 403
            h = _headers(admin_email)  # pre-deactivation token
            assert client.get("/api/auth/me", headers=h).status_code == 403
            assert client.get(f"/api/students/{ids[0]}", headers=h).status_code == 403
            assert client.get("/api/students/", headers=h).status_code == 403
            assert (
                client.post("/api/payments/orders", headers=h, json={"fee_id": ids[1]}).status_code
                == 403
            )
    finally:
        auth_routes.get_client_ip = orig
        _cleanup(school_ids=school_ids, user_ids=user_ids, ips=ips)


# ------------------------------------------------------------- passwords
def test_password_boundaries_empty_7_8_multibyte72_and_register_no_500(monkeypatch):
    """Bug: empty/short/>72-byte passwords crash register (500/IndexError
    via bcrypt truncation) or slip past the 8..72-byte policy."""
    suffix = uuid4().hex
    ip = _ip(suffix)
    monkeypatch.setattr(auth_routes, "get_client_ip", lambda _r: ip)
    monkeypatch.setattr(auth_routes, "send_otp_email", lambda **_kw: None)

    # Unit: exact boundaries. No uppercase rule exists in the code.
    assert validate_password_strength("abcd1234") == "abcd1234"  # exactly 8, no upper
    assert validate_password_strength("é" * 35 + "a1") == "é" * 35 + "a1"  # exactly 72 bytes
    for bad in (
        "",  # empty must raise ValueError, not IndexError/crash
        "abcd123",  # 7 chars
        "12345678",  # no letter
        "abcdefgh",  # no digit
        "é" * 35 + "a12",  # 73 UTF-8 bytes (38 chars) - byte limit, not char limit
        "é" * 36 + "a1",  # 74 bytes
        "a1" * 37,  # 74 ASCII bytes
    ):
        with pytest.raises(ValueError):
            validate_password_strength(bad)
    assert verify_password("é" * 40 + "a1", _TEST_HASH) is False  # >72B: False, no raise

    emails = [f"pw-boundary-{suffix}@example.com"]
    try:
        with TestClient(app) as client:
            for bad in ("", "abcd123", "12345678", "abcdefgh", "é" * 36 + "a1"):
                res = client.post(
                    "/api/auth/register",
                    json={"email": emails[0], "password": bad},
                )
                assert res.status_code == 400, (bad, res.text)
    finally:
        _cleanup(emails=emails, ips=[ip])


# ------------------------------------------------------------------- OTP
def _seed_email_otp(session, email, code, *, expires_at, attempts=0):
    now = datetime.now(timezone.utc)
    session.add(
        PendingRegistration(
            email=email,
            hashed_password=_TEST_HASH,
            role="parent",
            created_at=now,
            expires_at=now + timedelta(minutes=15),
        )
    )
    session.add(
        OTP(
            email=email,
            otp_hash=protect_otp(code, email),
            expires_at=expires_at,
            created_at=now - timedelta(minutes=1),
            attempts=attempts,
        )
    )
    session.commit()


def test_email_otp_reuse_after_success_is_400():
    """Bug: consumed email OTP can be replayed to register a second account."""
    create_db_and_tables()
    suffix = uuid4().hex
    ip = _ip(suffix)
    email = f"otp-reuse-{suffix}@example.com"
    orig = auth_routes.get_client_ip
    auth_routes.get_client_ip = lambda _r: ip
    try:
        with Session(engine) as session:
            _seed_email_otp(
                session, email, "135790",
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            )
        with TestClient(app) as client:
            assert (
                client.post("/api/auth/verify_otp", json={"email": email, "otp_code": "135790"}).status_code
                == 200
            )
            assert (
                client.post("/api/auth/verify_otp", json={"email": email, "otp_code": "135790"}).status_code
                == 400
            )
        with Session(engine) as session:
            created = session.exec(select(User).where(User.email == email)).all()
            assert len(created) == 1
    finally:
        auth_routes.get_client_ip = orig
        _cleanup(emails=[email], ips=[ip])


def test_email_otp_expired_lockout_and_cross_email_binding():
    """Bug: expired OTP still works; unlimited guesses then correct code
    accepted after lockout; school A's code verifies a different email
    (OTP not bound to its identifier)."""
    create_db_and_tables()
    suffix = uuid4().hex
    ip = _ip(suffix)
    expired_email = f"otp-expired-{suffix}@example.com"
    lock_email = f"otp-lock-{suffix}@example.com"
    cross_a = f"otp-cross-a-{suffix}@example.com"
    cross_b = f"otp-cross-b-{suffix}@example.com"
    emails = [expired_email, lock_email, cross_a, cross_b]
    now = datetime.now(timezone.utc)
    with Session(engine) as session:
        _seed_email_otp(session, expired_email, "135790", expires_at=now - timedelta(minutes=1))
        _seed_email_otp(session, lock_email, "246810", expires_at=now + timedelta(minutes=5))
        _seed_email_otp(session, cross_a, "112233", expires_at=now + timedelta(minutes=5))
        _seed_email_otp(session, cross_b, "445566", expires_at=now + timedelta(minutes=5))

    orig = auth_routes.get_client_ip
    auth_routes.get_client_ip = lambda _r: ip
    try:
        with TestClient(app) as client:
            assert (
                client.post("/api/auth/verify_otp", json={"email": expired_email, "otp_code": "135790"}).status_code
                == 400
            )
            for _ in range(3):
                assert (
                    client.post("/api/auth/verify_otp", json={"email": lock_email, "otp_code": "000000"}).status_code
                    == 400
                )
            # attempts==3 now: even the CORRECT code must be locked out.
            assert (
                client.post("/api/auth/verify_otp", json={"email": lock_email, "otp_code": "246810"}).status_code
                == 429
            )
            # A's code submitted for B: hash is identifier-bound -> 400.
            assert (
                client.post("/api/auth/verify_otp", json={"email": cross_b, "otp_code": "112233"}).status_code
                == 400
            )
        with Session(engine) as session:
            for email in (expired_email, lock_email, cross_b):
                assert session.exec(select(User).where(User.email == email)).first() is None
            cross_b_otp = session.exec(select(OTP).where(OTP.email == cross_b)).first()
            assert cross_b_otp is not None and cross_b_otp.attempts == 1
    finally:
        auth_routes.get_client_ip = orig
        _cleanup(emails=emails, ips=[ip])


def _seed_phone_otp(session, user_id, phone, code, *, expires_at, attempts=0):
    session.add(
        PhoneOTP(
            user_id=user_id,
            phone=phone,
            otp_hash=protect_otp(code, phone),
            expires_at=expires_at,
            attempts=attempts,
        )
    )
    session.commit()


def test_phone_otp_only_in_other_school_not_linkable_dual_school_links_own():
    """Bug: phone OTP links a parent from ANOTHER school (same phone in
    both schools links the foreign parent instead of the user's own)."""
    create_db_and_tables()
    suffix = uuid4().hex
    ip = _ip(suffix)
    school_ids, user_ids, parent_ids = [], [], []
    phone_b_only, phone_both = _phone(suffix, 11), _phone(suffix, 12)
    with Session(engine) as session:
        school_a = _school(session, f"PhoneOTP A {suffix}")
        school_b = _school(session, f"PhoneOTP B {suffix}")
        school_ids += [school_a.id, school_b.id]
        parent_b_only = _parent(session, f"B Only {suffix}", phone_b_only, school_b.id)
        parent_a_both = _parent(session, f"A Both {suffix}", phone_both, school_a.id)
        parent_b_both = _parent(session, f"B Both {suffix}", phone_both, school_b.id)
        parent_ids += [parent_b_only.id, parent_a_both.id, parent_b_both.id]
        user = _user(session, f"phone-cross-{suffix}@example.com", "parent", school_a.id)
        user_ids.append(user.id)
        now = datetime.now(timezone.utc)
        _seed_phone_otp(session, user.id, phone_b_only, "135790", expires_at=now + timedelta(minutes=5))
        _seed_phone_otp(session, user.id, phone_both, "246810", expires_at=now + timedelta(minutes=5))
        expected = (user.id, parent_a_both.id, school_a.id)

    orig = auth_routes.get_client_ip
    auth_routes.get_client_ip = lambda _r: ip
    try:
        with TestClient(app) as client:
            h = _headers(user.email)
            res = client.post(
                "/api/auth/phone/verify-otp", headers=h,
                json={"phone": phone_b_only, "otp_code": "135790"},
            )
            assert res.status_code == 400
            with Session(engine) as session:
                row = session.get(User, expected[0])
                assert row.parent_id is None and row.school_id == expected[2]
            res2 = client.post(
                "/api/auth/phone/verify-otp", headers=h,
                json={"phone": phone_both, "otp_code": "246810"},
            )
            assert res2.status_code == 200
            assert res2.json()["Parent_id"] == expected[1]  # own school, not B's
            with Session(engine) as session:
                row = session.get(User, expected[0])
                assert row.parent_id == expected[1] and row.school_id == expected[2]
    finally:
        auth_routes.get_client_ip = orig
        _cleanup(school_ids=school_ids, user_ids=user_ids, parent_ids=parent_ids, ips=[ip])


def test_phone_otp_expired_lockout_and_reuse():
    """Bug: expired phone OTP works; correct code accepted after 3 wrong
    attempts; consumed phone OTP links again on replay."""
    create_db_and_tables()
    suffix = uuid4().hex
    ip = _ip(suffix)
    school_ids, user_ids, parent_ids = [], [], []
    phone_lock, phone_exp, phone_ok = _phone(suffix, 21), _phone(suffix, 22), _phone(suffix, 23)
    with Session(engine) as session:
        school = _school(session, f"PhoneOTP Lifecycle {suffix}")
        school_ids.append(school.id)
        parent = _parent(session, f"Lifecycle Parent {suffix}", phone_ok, school.id)
        parent_ids.append(parent.id)
        user = _user(session, f"phone-life-{suffix}@example.com", "parent", school.id)
        user_ids.append(user.id)
        now = datetime.now(timezone.utc)
        _seed_phone_otp(session, user.id, phone_lock, "135790", expires_at=now + timedelta(minutes=5))
        _seed_phone_otp(session, user.id, phone_exp, "246810", expires_at=now - timedelta(minutes=1))
        _seed_phone_otp(session, user.id, phone_ok, "112233", expires_at=now + timedelta(minutes=5))
        uid = user.id
        pid = parent.id

    orig = auth_routes.get_client_ip
    auth_routes.get_client_ip = lambda _r: ip
    try:
        with TestClient(app) as client:
            h = _headers(user.email)
            for _ in range(3):
                assert (
                    client.post("/api/auth/phone/verify-otp", headers=h, json={"phone": phone_lock, "otp_code": "000000"}).status_code
                    == 400
                )
            assert (
                client.post("/api/auth/phone/verify-otp", headers=h, json={"phone": phone_lock, "otp_code": "135790"}).status_code
                == 429
            )
            assert (
                client.post("/api/auth/phone/verify-otp", headers=h, json={"phone": phone_exp, "otp_code": "246810"}).status_code
                == 400
            )
            assert (
                client.post("/api/auth/phone/verify-otp", headers=h, json={"phone": phone_ok, "otp_code": "112233"}).status_code
                == 200
            )
            assert (
                client.post("/api/auth/phone/verify-otp", headers=h, json={"phone": phone_ok, "otp_code": "112233"}).status_code
                == 400
            )
        with Session(engine) as session:
            row = session.get(User, uid)
            assert row.parent_id == pid
    finally:
        auth_routes.get_client_ip = orig
        _cleanup(school_ids=school_ids, user_ids=user_ids, parent_ids=parent_ids, ips=[ip])


# ------------------------------------------------------------ cross-school
def test_cross_school_admin_student_parent_fee_404_and_lists_never_leak():
    """Bug: admin A reads/patches/deletes B's student, parent, or fee;
    list/search endpoints leak B rows; fee assign creates fees for B."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids, parent_ids = [], [], []
    with Session(engine) as session:
        school_a = _school(session, f"Cross A {suffix}")
        school_b = _school(session, f"Cross B {suffix}")
        school_ids += [school_a.id, school_b.id]
        admin_a = _user(session, f"cross-admin-a-{suffix}@example.com", "admin", school_a.id)
        admin_b = _user(session, f"cross-admin-b-{suffix}@example.com", "admin", school_b.id)
        user_ids += [admin_a.id, admin_b.id]
        parent_a = _parent(session, f"Cross Parent A {suffix}", _phone(suffix, 31), school_a.id)
        parent_b = _parent(session, f"Cross Parent B {suffix}", _phone(suffix, 32), school_b.id)
        parent_ids += [parent_a.id, parent_b.id]
        student_a = _student(session, f"Cross Kid A {suffix}", _phone(suffix, 33), school_a.id, parent_a.id)
        student_b = _student(session, f"Cross Kid B {suffix}", _phone(suffix, 34), school_b.id, parent_b.id)
        fee_a = _fee(session, student_a.id, school_a.id)
        fee_b = _fee(session, student_b.id, school_b.id)
        _payment(session, fee_b.id, student_b.id, school_b.id, recorded_by=admin_b.id)
        ids = (admin_a.email, admin_b.email, student_a.id, student_b.id,
               fee_a.id, fee_b.id, parent_a.id, parent_b.id, school_a.id)

    try:
        with TestClient(app) as client:
            h, hb = _headers(ids[0]), _headers(ids[1])
            assert client.get(f"/api/students/{ids[3]}", headers=h).status_code == 404
            assert client.patch(f"/api/students/{ids[3]}", headers=h, json={"student_name": "Hijacked"}).status_code == 404
            assert client.delete(f"/api/students/{ids[3]}", headers=h).status_code == 404
            assert client.get(f"/api/parents/{ids[7]}", headers=h).status_code == 404
            assert client.patch(f"/api/parents/{ids[7]}", headers=h, json={"name": "Hijacked"}).status_code == 404
            assert client.delete(f"/api/parents/{ids[7]}", headers=h).status_code == 404
            assert client.get(f"/api/fees/{ids[5]}", headers=h).status_code == 404
            assert client.patch(f"/api/fees/{ids[5]}", headers=h, json={"fee_amount": 1}).status_code == 404
            assert client.delete(f"/api/fees/{ids[5]}", headers=h).status_code == 404
            assert (
                client.post("/api/fees/", headers=h, json={
                    "student_id": ids[3], "fee_amount": 500, "month": "April",
                    "academic_year": 2026, "fee_type": "tuition",
                }).status_code
                == 404
            )
            # B rows untouched
            with Session(engine) as session:
                row = session.get(StudentBlueprint, ids[3])
                assert row.student_name == f"Cross Kid B {suffix}"
                assert session.get(FeeObligation, ids[5]).fee_amount == 1000
            # Lists/search never leak B
            for path, key in (("/api/students/", "data"), ("/api/fees/", "data"),
                              ("/api/parents/", "data"), ("/api/payments/", "data")):
                res = client.get(path, headers=h)
                assert res.status_code == 200
                assert res.json()["total"] == (0 if "payments" in path else 1), path
                assert all(r["school_id"] == ids[8] for r in res.json()[key]) if res.json()[key] else True
            searched = client.get("/api/students/", headers=h, params={"search": f"Cross Kid B {suffix}"})
            assert searched.json()["total"] == 0
            # Assign (same grade "1" in both schools) creates only A's fee.
            assign = client.post("/api/fees/assign", headers=h, json={
                "target_class": "1", "target_month": "March",
                "assign_fees": 700, "academic_year": 2026,
            })
            assert assign.status_code == 200 and assign.json()["count"] == 1
            fees_b = client.get(f"/api/students/student/{ids[3]}", headers=hb)
            assert [r["month"] for r in fees_b.json()] == ["January"]
            fees_a = client.get(f"/api/students/student/{ids[2]}", headers=h)
            assert sorted(r["month"] for r in fees_a.json()) == ["January", "March"]
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids, parent_ids=parent_ids)


def test_cross_school_admin_payment_order_verify_and_reverse_404():
    """Bug: admin A creates/verifies a payment order, records a manual
    payment, or reverses a payment against school B's fee/payment."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids = [], []
    with Session(engine) as session:
        school_a = _school(session, f"PayCross A {suffix}")
        school_b = _school(session, f"PayCross B {suffix}")
        school_ids += [school_a.id, school_b.id]
        admin_a = _user(session, f"paycross-a-{suffix}@example.com", "admin", school_a.id)
        admin_b = _user(session, f"paycross-b-{suffix}@example.com", "admin", school_b.id)
        user_ids += [admin_a.id, admin_b.id]
        student_b = _student(session, f"PayCross Kid B {suffix}", _phone(suffix, 41), school_b.id)
        fee_b = _fee(session, student_b.id, school_b.id)
        payment_b = _payment(session, fee_b.id, student_b.id, school_b.id, recorded_by=admin_b.id)
        order_b = PaymentOrder(
            school_id=school_b.id, fee_id=fee_b.id, user_id=admin_b.id,
            expected_amount=900, gateway_order_id=f"order_x_{suffix}",
            status="CREATED",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        session.add(order_b)
        session.commit()
        session.refresh(order_b)
        ids = (admin_a.email, student_b.id, fee_b.id, payment_b.id, order_b.id)

    try:
        with TestClient(app) as client:
            h = _headers(ids[0])
            assert client.get(f"/api/payments/student/{ids[1]}", headers=h).status_code == 404
            assert client.get("/api/payments/", headers=h).json()["total"] == 0
            assert client.post("/api/payments/orders", headers=h, json={"fee_id": ids[2]}).status_code == 404
            assert (
                client.post(
                    f"/api/payments/orders/{ids[4]}/verify", headers=h,
                    json={"gateway_payment_id": f"pay_x_{suffix}"},
                ).status_code
                == 404
            )
            assert (
                client.post(
                    f"/api/payments/{ids[3]}/reverse", headers=h,
                    json={"status": "REVERSED", "reason": "cross school attempt"},
                ).status_code
                == 404
            )
        with Session(engine) as session:
            assert session.get(Payment, ids[3]).status == "SUCCESS"
            assert session.get(PaymentOrder, ids[4]).status == "CREATED"
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids)


def test_cross_school_manual_payment_with_idempotency_key_is_404():
    """Bug: manual payment (with a valid Idempotency-Key) against B's fee
    succeeds for admin A because the school check is skipped on that path."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids = [], []
    with Session(engine) as session:
        school_a = _school(session, f"ManualPay A {suffix}")
        school_b = _school(session, f"ManualPay B {suffix}")
        school_ids += [school_a.id, school_b.id]
        admin_a = _user(session, f"manualpay-a-{suffix}@example.com", "admin", school_a.id)
        user_ids.append(admin_a.id)
        student_b = _student(session, f"ManualPay Kid B {suffix}", _phone(suffix, 51), school_b.id)
        fee_b = _fee(session, student_b.id, school_b.id)
        ids = (admin_a.email, student_b.id, fee_b.id)

    try:
        with TestClient(app) as client:
            h = {**_headers(ids[0]), "Idempotency-Key": f"cross-pay-{suffix}"}
            res = client.post(
                "/api/payments/", headers=h,
                json={"fee_id": ids[2], "student_id": ids[1], "amount": 100},
            )
            assert res.status_code == 404
        with Session(engine) as session:
            assert session.get(FeeObligation, ids[2]).fee_status == "pending"
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids)


# ------------------------------------------------------- parent vs admin
def test_parent_role_forbidden_on_all_admin_only_endpoints():
    """Bug: parent reaches admin-only writes (fee assign/create, student
    create/delete, payment reverse, reconcile, parent CRUD, admin create)."""
    create_db_and_tables()
    suffix = uuid4().hex
    school_ids, user_ids, parent_ids = [], [], []
    with Session(engine) as session:
        school = _school(session, f"ParentAdminGate {suffix}")
        school_ids.append(school.id)
        parent = _parent(session, f"Gate Parent {suffix}", _phone(suffix, 61), school.id)
        parent_ids.append(parent.id)
        parent_user = _user(
            session, f"gate-parent-{suffix}@example.com", "parent", school.id,
            parent_id=parent.id,
        )
        user_ids.append(parent_user.id)
        student = _student(session, f"Gate Kid {suffix}", _phone(suffix, 62), school.id, parent.id)
        fee = _fee(session, student.id, school.id)
        payment = _payment(session, fee.id, student.id, school.id, recorded_by=parent_user.id)
        ids = (parent_user.email, student.id, fee.id, payment.id, parent.id)

    try:
        with TestClient(app) as client:
            h = _headers(ids[0])
            cases = [
                ("POST", "/api/students/", {"student_name": "New Kid", "phone": _phone(suffix, 63), "grade": "3", "tuition_fee": 1000}),
                ("PATCH", f"/api/students/{ids[1]}", {"student_name": "Hijacked"}),
                ("DELETE", f"/api/students/{ids[1]}", None),
                ("POST", "/api/fees/", {"student_id": ids[1], "fee_amount": 100, "month": "May", "academic_year": 2026, "fee_type": "tuition"}),
                ("PATCH", f"/api/fees/{ids[2]}", {"fee_amount": 1}),
                ("DELETE", f"/api/fees/{ids[2]}", None),
                ("POST", "/api/fees/assign", {"target_class": "1", "target_month": "June", "assign_fees": 100, "academic_year": 2026}),
                ("POST", "/api/parents/", {"name": "New Parent", "phone": _phone(suffix, 64)}),
                ("PATCH", f"/api/parents/{ids[4]}", {"name": "Hijacked"}),
                ("DELETE", f"/api/parents/{ids[4]}", None),
                ("POST", f"/api/payments/{ids[3]}/reverse", {"status": "REVERSED", "reason": "parent attempt"}),
                ("POST", "/api/payments/orders/reconcile", None),
                ("POST", "/api/auth/admins", {"email": f"gate-new-admin-{suffix}@example.com", "password": "StrongPass1"}),
            ]
            for method, path, body in cases:
                res = client.request(method, path, headers=h, json=body)
                assert res.status_code == 403, (method, path, res.status_code)
            with Session(engine) as session:
                assert session.get(StudentBlueprint, ids[1]).student_name == f"Gate Kid {suffix}"
                assert session.get(FeeObligation, ids[2]).fee_amount == 1000
                assert session.get(Payment, ids[3]).status == "SUCCESS"
    finally:
        _cleanup(school_ids=school_ids, user_ids=user_ids, parent_ids=parent_ids,
                 emails=[f"gate-new-admin-{suffix}@example.com"])
