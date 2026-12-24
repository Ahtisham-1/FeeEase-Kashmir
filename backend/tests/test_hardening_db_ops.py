"""Hardening tests: DB integrity, audit trail, cleanup boundaries, proxy/rate-limit, CORS, pagination.

Bug-finder expectations (currently failing by design, see report):
- cleanup strict ``<`` leaves rows expiring exactly at ``now`` alive
- student/parent search uses unescaped ILIKE, so ``%``/``_`` act as wildcards
- student/parent creation writes no audit row
"""

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select
from starlette.datastructures import Headers

from app.cleanup import cleanup_expired_records
from app.database import engine
from app.main import _allowed_cors_origins, app
from app.models.audit_log import AuditLog
from app.models.email_otp import OTP
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_idempotency import PaymentIdempotency
from app.models.payment_order import PaymentOrder
from app.models.phone_otp import PhoneOTP
from app.models.rate_limit import RateLimitEvent
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.rate_limiter import REQUEST_LIMIT, WINDOW_SECONDS, check_rate_limit, get_client_ip
from app.security import create_access_token, hash_password


def _phone(seed: int) -> str:
    first = 6 + (seed % 4)
    rest = (seed * 7919 + 12345) % 1_000_000_000
    return f"+91{first}{rest:09d}"


def _make_admin(suffix: str) -> tuple[int, int, dict[str, str]]:
    with Session(engine) as session:
        school = School(name=f"Hardening {suffix}")
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        admin = User(
            email=f"hard-admin-{suffix}@example.com",
            hashed_password=hash_password("StrongPass1"),
            role="admin",
            school_id=school.id,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
        assert admin.id is not None
        headers = {"Authorization": f"Bearer {create_access_token({'sub': admin.email})}"}
        return school.id, admin.id, headers


def _teardown_schools(school_ids: list[int | None]) -> None:
    with Session(engine) as session:
        for sid in school_ids:
            if sid is None:
                continue
            user_ids = [
                u.id
                for u in session.exec(select(User).where(User.school_id == sid)).all()
                if u.id is not None
            ]
            if user_ids:
                for otp in session.exec(
                    select(PhoneOTP).where(col(PhoneOTP.user_id).in_(user_ids))
                ).all():
                    session.delete(otp)
                for ev in session.exec(
                    select(RateLimitEvent).where(
                        col(RateLimitEvent.ip_address).in_(
                            [f"payment-user:{uid}" for uid in user_ids]
                        )
                    )
                ).all():
                    session.delete(ev)
                session.flush()
            for model in (
                AuditLog,
                PaymentIdempotency,
                PaymentOrder,
                Payment,
                FeeObligation,
                StudentBlueprint,
                User,
                ParentBlueprint,
            ):
                for row in session.exec(
                    select(model).where(col(model.school_id) == sid)  # type: ignore[attr-defined]
                ).all():
                    session.delete(row)
                session.flush()
            school = session.get(School, sid)
            if school is not None:
                session.delete(school)
            session.flush()
        session.commit()


def _audits(school_id: int, action: str | None = None) -> list[AuditLog]:
    with Session(engine) as session:
        stmt = select(AuditLog).where(AuditLog.school_id == school_id)
        if action:
            stmt = stmt.where(AuditLog.action == action)
        rows = session.exec(stmt.order_by(col(AuditLog.id))).all()
        session.expunge_all()
        return list(rows)


def _add_student(school_id: int, suffix: str, name: str | None = None, phone: str | None = None) -> int:
    with Session(engine) as session:
        student = StudentBlueprint(
            student_name=name or f"Hard Student {suffix}",
            phone=phone or _phone(int(suffix[:8], 16)),
            grade="5",
            tuition_fee=1500,
            school_id=school_id,
        )
        session.add(student)
        session.commit()
        session.refresh(student)
        assert student.id is not None
        return student.id


def _add_fee(school_id: int, student_id: int, month: str = "April", amount: int = 1500, status: str = "pending") -> int:
    with Session(engine) as session:
        fee = FeeObligation(
            student_id=student_id,
            school_id=school_id,
            fee_amount=amount,
            month=month,
            academic_year=2027,
            fee_type="tuition",
            fee_status=status,
        )
        session.add(fee)
        session.commit()
        session.refresh(fee)
        assert fee.id is not None
        return fee.id


def test_audit_archive_restore_toggles_and_fee_delete_blocked_writes_no_delete_audit():
    suffix = uuid4().hex[:10]
    school_id, admin_id, headers = _make_admin(suffix)
    try:
        with TestClient(app) as client:
            parent_res = client.post(
                "/api/parents/", headers=headers,
                json={"name": f"Audit Parent {suffix}", "phone": _phone(int(suffix[:8], 16) + 7)},
            )
            assert parent_res.status_code == 200
            parent_id = parent_res.json()["id"]

            student_id = _add_student(school_id, suffix)

            assert client.patch(f"/api/students/{student_id}", headers=headers, json={"is_active": False}).status_code == 200
            assert client.patch(f"/api/students/{student_id}", headers=headers, json={"is_active": True}).status_code == 200
            assert client.patch(f"/api/parents/{parent_id}", headers=headers, json={"is_active": False}).status_code == 200
            assert client.patch(f"/api/parents/{parent_id}", headers=headers, json={"is_active": True}).status_code == 200

            rows = _audits(school_id)
            by_action = {r.action: r for r in rows}
            for action, entity_type, entity_id in (
                ("student.archived", "student", student_id),
                ("student.restored", "student", student_id),
                ("parent.archived", "parent", parent_id),
                ("parent.restored", "parent", parent_id),
            ):
                row = by_action.get(action)
                assert row is not None, f"missing audit {action}"
                assert row.entity_type == entity_type and row.entity_id == entity_id
                assert row.actor_user_id == admin_id
                assert row.before_json == {"is_active": True} or row.before_json == {"is_active": False}
                assert row.after_json in ({"is_active": True}, {"is_active": False})

            # Fee with a payment: delete blocked (409), fee survives, no fee.deleted audit.
            fee_id = _add_fee(school_id, student_id)
            with Session(engine) as session:
                session.add(Payment(
                    amount=1500, date_time="2027-04-05T10:00:00Z", fee_id=fee_id,
                    student_id=student_id, school_id=school_id, status="SUCCESS",
                ))
                session.commit()
            assert client.delete(f"/api/fees/{fee_id}", headers=headers).status_code == 409
            assert _audits(school_id, "fee.deleted") == []
            with Session(engine) as session:
                assert session.get(FeeObligation, fee_id) is not None
    finally:
        _teardown_schools([school_id])


def test_audit_payment_created_and_admin_created_have_no_secrets_and_no_mutation_endpoint():
    suffix = uuid4().hex[:10]
    school_id, admin_id, headers = _make_admin(suffix)
    try:
        with TestClient(app) as client:
            # admin.created: after_json must carry no password/hash/secret material.
            new_email = f"hard-second-admin-{suffix}@example.com"
            res = client.post("/api/auth/admins", headers=headers, json={"email": new_email, "password": "StrongPass1"})
            assert res.status_code == 200
            created_id = res.json()["id"]
            rows = _audits(school_id, "admin.created")
            assert len(rows) == 1
            row = rows[0]
            assert row.entity_type == "user" and row.entity_id == created_id
            assert row.actor_user_id == admin_id
            assert row.after_json == {"email": new_email, "role": "admin"}
            blob = json.dumps([row.before_json, row.after_json]).lower()
            for forbidden in ("hashed_password", "password", "secret", "token", "strongpass1"):
                assert forbidden not in blob

            # payment.created via API (manual cash payment by admin).
            student_id = _add_student(school_id, suffix)
            fee_id = _add_fee(school_id, student_id)
            pay = client.post(
                "/api/payments/",
                headers={**headers, "Idempotency-Key": f"audit-payment-{suffix}"},
                json={"amount": 1500, "fee_id": fee_id, "student_id": student_id},
            )
            assert pay.status_code == 200, pay.text
            payment_id = pay.json()["id"]
            rows = _audits(school_id, "payment.created")
            assert len(rows) == 1
            row = rows[0]
            assert row.entity_type == "payment" and row.entity_id == payment_id
            assert row.actor_user_id == admin_id
            assert row.before_json == {"fee_status": "pending"}
            assert row.after_json["amount"] == 1500 and row.after_json["status"] == "SUCCESS"
            assert row.after_json["fee_status"] == "paid"
            blob = json.dumps([row.before_json, row.after_json]).lower()
            for forbidden in ("hashed_password", "password", "secret", "gateway_signature"):
                assert forbidden not in blob

            # Audit trail is append-only over HTTP: no update/delete route may exist.
            audit_id = row.id
            for method, url in (
                ("patch", f"/api/audit-logs/{audit_id}"),
                ("delete", f"/api/audit-logs/{audit_id}"),
                ("put", f"/api/audit-logs/{audit_id}"),
                ("delete", "/api/audit-logs"),
                ("patch", f"/api/audit/{audit_id}"),
                ("delete", f"/api/audit/{audit_id}"),
            ):
                resp = client.request(method, url, headers=headers, json={"action": "tampered"})
                assert resp.status_code in (404, 405), (method, url, resp.status_code)
                assert resp.status_code != 500
            # Row untouched by the tamper attempts.
            assert _audits(school_id, "payment.created")[0].after_json["amount"] == 1500
    finally:
        _teardown_schools([school_id])


def test_audit_create_student_and_parent_records_audit_rows():
    """Bug target: create_student/create_parent currently write no audit row."""
    suffix = uuid4().hex[:10]
    school_id, admin_id, headers = _make_admin(suffix)
    try:
        with TestClient(app) as client:
            parent_res = client.post(
                "/api/parents/", headers=headers,
                json={"name": f"Created Parent {suffix}", "phone": _phone(int(suffix[:8], 16) + 11)},
            )
            assert parent_res.status_code == 200
            parent_id = parent_res.json()["id"]

            student_res = client.post(
                "/api/students/", headers=headers,
                json={
                    "student_name": f"Created Student {suffix}",
                    "phone": _phone(int(suffix[:8], 16) + 12),
                    "grade": "5", "tuition_fee": 1500, "parent_id": parent_id,
                },
            )
            assert student_res.status_code == 200
            student_id = student_res.json()["id"]

        rows = _audits(school_id)
        created = [
            r for r in rows
            if r.entity_id in (parent_id, student_id) and "creat" in r.action.lower()
        ]
        assert {r.entity_id for r in created} == {parent_id, student_id}
        for r in created:
            assert r.actor_user_id == admin_id and r.school_id == school_id
    finally:
        _teardown_schools([school_id])


def test_db_check_constraints_reject_zero_and_negative_money():
    suffix = uuid4().hex[:10]
    school_id, _admin_id, _headers = _make_admin(suffix)
    phone = _phone(int(suffix[:8], 16) + 21)
    try:
        student_id = _add_student(school_id, suffix, phone=phone)
        fee_id = _add_fee(school_id, student_id)
        bad_students = [
            {"tuition_fee": 0, "transport_fee": 0},
            {"tuition_fee": -1, "transport_fee": 0},
            {"tuition_fee": 1000, "transport_fee": -1},
        ]
        with Session(engine) as session:
            for kw in bad_students:
                session.add(StudentBlueprint(
                    student_name="Bad Money", phone=phone, grade="5", school_id=school_id, **kw,
                ))
                with pytest.raises(IntegrityError):
                    session.commit()
                session.rollback()

            session.add(FeeObligation(
                student_id=student_id, school_id=school_id, fee_amount=0,
                month="June", academic_year=2027, fee_type="tuition",
            ))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            session.add(Payment(
                amount=0, date_time="2027-04-05T10:00:00Z", fee_id=fee_id,
                student_id=student_id, school_id=school_id, status="SUCCESS",
            ))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
    finally:
        _teardown_schools([school_id])


def test_parent_phone_unique_scoped_per_school_and_api_dedupes_same_school():
    suffix = uuid4().hex[:10]
    school_a, _a, headers_a = _make_admin(suffix + "a")
    school_b, _b, _headers_b = _make_admin(suffix + "b")
    phone = _phone(int(suffix[:8], 16) + 31)
    try:
        with Session(engine) as session:
            session.add_all([
                ParentBlueprint(name="Same Phone A", phone=phone, school_id=school_a),
                ParentBlueprint(name="Same Phone B", phone=phone, school_id=school_b),
            ])
            session.commit()  # same phone in different schools is allowed

            session.add(ParentBlueprint(name="Dup Same School", phone=phone, school_id=school_a))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

        # API create for an existing (school, phone) returns the existing row, no duplicate.
        with TestClient(app) as client:
            first = client.post("/api/parents/", headers=headers_a, json={"name": "Api Parent", "phone": phone})
            second = client.post("/api/parents/", headers=headers_a, json={"name": "Api Parent Copy", "phone": phone})
            assert first.status_code == 200 and second.status_code == 200
            assert first.json()["id"] == second.json()["id"]
        with Session(engine) as session:
            rows = session.exec(
                select(ParentBlueprint).where(ParentBlueprint.school_id == school_a, ParentBlueprint.phone == phone)
            ).all()
            assert len(rows) == 1
    finally:
        _teardown_schools([school_a, school_b])


def test_duplicate_fee_tuple_and_gateway_payment_id_across_schools_rejected():
    suffix = uuid4().hex[:10]
    school_a, _a, headers_a = _make_admin(suffix + "a")
    school_b, _b, _hb = _make_admin(suffix + "b")
    try:
        student_a = _add_student(school_a, suffix)
        student_b = _add_student(school_b, suffix)
        fee_a = _add_fee(school_a, student_a)
        fee_b = _add_fee(school_b, student_b)

        with TestClient(app) as client:
            dup = client.post(
                "/api/fees/", headers=headers_a,
                json={"student_id": student_a, "fee_amount": 1500, "month": "April", "academic_year": 2027, "fee_type": "tuition"},
            )
            assert dup.status_code == 409

        gateway_id = f"pay_hard_{suffix}"
        with Session(engine) as session:
            session.add(Payment(
                amount=1500, date_time="2027-04-05T10:00:00Z", fee_id=fee_a,
                student_id=student_a, school_id=school_a, status="SUCCESS",
                gateway_provider="razorpay", gateway_payment_id=gateway_id,
            ))
            session.commit()

            # Same (provider, payment_id) on a different fee/school must fail globally.
            session.add(Payment(
                amount=1500, date_time="2027-04-06T10:00:00Z", fee_id=fee_b,
                student_id=student_b, school_id=school_b, status="SUCCESS",
                gateway_provider="razorpay", gateway_payment_id=gateway_id,
            ))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()

            # Different provider with same payment id is a distinct composite key: allowed.
            session.add(Payment(
                amount=1500, date_time="2027-04-06T10:00:00Z", fee_id=fee_b,
                student_id=student_b, school_id=school_b, status="SUCCESS",
                gateway_provider="cashfree", gateway_payment_id=gateway_id,
            ))
            session.commit()
    finally:
        _teardown_schools([school_a, school_b])


def test_school_delete_restricted_and_fee_delete_blocked_by_expired_payment_order():
    suffix = uuid4().hex[:10]
    school_id, admin_id, headers = _make_admin(suffix)
    try:
        student_id = _add_student(school_id, suffix)
        fee_id = _add_fee(school_id, student_id)
        now = datetime.now(timezone.utc)
        with Session(engine) as session:
            session.add(PaymentOrder(
                school_id=school_id, fee_id=fee_id, user_id=admin_id, expected_amount=1500,
                currency="INR", gateway_provider="razorpay",
                gateway_order_id=f"order_hard_{suffix}", status="EXPIRED",
                created_at=now - timedelta(minutes=30), expires_at=now - timedelta(minutes=15),
            ))
            session.commit()

            school = session.get(School, school_id)
            assert school is not None
            session.delete(school)
            with pytest.raises(IntegrityError):  # RESTRICT, not cascade, not silent success
                session.commit()
            session.rollback()
            assert session.get(School, school_id) is not None

        with TestClient(app) as client:
            # Any payment order (even EXPIRED) blocks fee deletion with 409.
            assert client.delete(f"/api/fees/{fee_id}", headers=headers).status_code == 409
        assert _audits(school_id, "fee.deleted") == []
    finally:
        _teardown_schools([school_id])


def test_cleanup_ttl_boundary_expires_at_now_and_second_run_is_noop_for_seeded_rows():
    """Bug target: cleanup uses ``expires_at < now`` so rows expiring exactly at now survive."""
    suffix = uuid4().hex[:10]
    school_id, admin_id, _headers = _make_admin(suffix)
    fixed_now = datetime(2027, 1, 1, tzinfo=timezone.utc)
    email = f"hard-clean-{suffix}@example.com"
    phone = _phone(int(suffix[:8], 16) + 41)
    boundary_key = f"hard-boundary-{suffix}"
    future_key = f"hard-future-{suffix}"
    rate_key = f"hard-rate-{suffix}"
    ids: dict[str, int] = {}
    try:
        student_id = _add_student(school_id, suffix)
        fee_id = _add_fee(school_id, student_id)
        with Session(engine) as session:
            payment = Payment(
                amount=1500, date_time="2026-12-31T10:00:00Z", fee_id=fee_id,
                student_id=student_id, school_id=school_id, status="SUCCESS",
            )
            session.add(payment)
            session.flush()
            assert payment.id is not None
            rows = {
                "phone_boundary": PhoneOTP(user_id=admin_id, phone=phone, otp_hash="h", expires_at=fixed_now),
                "phone_future": PhoneOTP(user_id=admin_id, phone=phone, otp_hash="h", expires_at=fixed_now + timedelta(hours=1)),
                "email_boundary": OTP(email=email, otp_hash="h", expires_at=fixed_now, created_at=fixed_now - timedelta(minutes=5)),
                "email_future": OTP(email=email, otp_hash="h", expires_at=fixed_now + timedelta(hours=1), created_at=fixed_now),
                "idem_boundary": PaymentIdempotency(
                    school_id=school_id, user_id=admin_id, idempotency_key=boundary_key, fee_id=fee_id,
                    amount=1500, request_hash="x" * 64, payment_id=payment.id, expires_at=fixed_now,
                ),
                "idem_future": PaymentIdempotency(
                    school_id=school_id, user_id=admin_id, idempotency_key=future_key, fee_id=fee_id,
                    amount=1500, request_hash="x" * 64, payment_id=payment.id, expires_at=fixed_now + timedelta(hours=1),
                ),
                "rate_boundary": RateLimitEvent(ip_address=rate_key, created_at=fixed_now - timedelta(seconds=WINDOW_SECONDS)),
                "rate_future": RateLimitEvent(ip_address=rate_key, created_at=fixed_now - timedelta(seconds=WINDOW_SECONDS) + timedelta(seconds=1)),
            }
            session.add_all(rows.values())
            session.commit()
            for name, row in rows.items():
                session.refresh(row)
                assert row.id is not None
                ids[name] = row.id

        with Session(engine) as session:
            counts = cleanup_expired_records(session, now=fixed_now)
            assert set(counts) == {
                "phone_otp", "email_otp", "pending_registration",
                "revoked_token", "rate_limit", "payment_idempotency",
            }
            assert all(isinstance(v, int) and v >= 0 for v in counts.values())

            # Exact-boundary rows are expired at `now` and must be gone.
            assert session.get(PhoneOTP, ids["phone_boundary"]) is None
            assert session.get(OTP, ids["email_boundary"]) is None
            assert session.get(PaymentIdempotency, ids["idem_boundary"]) is None
            # Rate-limit boundary is inclusive (<= cutoff): gone.
            assert session.get(RateLimitEvent, ids["rate_boundary"]) is None
            # Unexpired rows survive.
            assert session.get(PhoneOTP, ids["phone_future"]) is not None
            assert session.get(OTP, ids["email_future"]) is not None
            assert session.get(PaymentIdempotency, ids["idem_future"]) is not None
            assert session.get(RateLimitEvent, ids["rate_future"]) is not None

            # Second run at same `now`: seeded expired rows are not resurrected/re-deleted.
            counts2 = cleanup_expired_records(session, now=fixed_now)
            assert counts2["phone_otp"] == 0 and counts2["email_otp"] == 0
            assert session.get(PhoneOTP, ids["phone_future"]) is not None
    finally:
        with Session(engine) as session:
            for model_name, row_id in (
                (PhoneOTP, ids.get("phone_future")),
                (OTP, ids.get("email_future")),
                (PaymentIdempotency, ids.get("idem_future")),
                (RateLimitEvent, ids.get("rate_future")),
            ):
                if row_id is not None:
                    row = session.get(model_name, row_id)
                    if row is not None:
                        session.delete(row)
            session.commit()
        _teardown_schools([school_id])


def _fake_request(peer_host: str | None, x_forwarded_for: str | None = None):
    raw = [(b"x-forwarded-for", x_forwarded_for.encode())] if x_forwarded_for else []
    return SimpleNamespace(
        client=SimpleNamespace(host=peer_host) if peer_host is not None else None,
        headers=Headers(raw=raw),
    )


def test_get_client_ip_proxy_trust_unset_ipv6_and_fallbacks(monkeypatch):
    # TRUSTED_PROXY_IPS unset/empty: spoofed XFF never creates a new bucket identity.
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    assert get_client_ip(_fake_request("198.51.100.42", "203.0.113.9")) == "198.51.100.42"
    assert get_client_ip(_fake_request("127.0.0.1", "203.0.113.9")) == "127.0.0.1"
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "   ")
    assert get_client_ip(_fake_request("127.0.0.1", "203.0.113.9")) == "127.0.0.1"

    # Missing / unparseable peer fallbacks.
    assert get_client_ip(_fake_request(None)) == "unknown"
    assert get_client_ip(_fake_request("")) == "unknown"
    assert get_client_ip(_fake_request("not-an-ip", "203.0.113.9")) == "not-an-ip"

    # IPv6: untrusted peer wins over XFF; trusted /48 peer honors first untrusted hop.
    monkeypatch.delenv("TRUSTED_PROXY_IPS", raising=False)
    assert get_client_ip(_fake_request("2001:db8::1", "203.0.113.9")) == "2001:db8::1"
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "2001:db8::/48")
    assert get_client_ip(_fake_request("2001:db8::10", "2001:db8:1::99")) == "2001:db8:1::99"
    assert get_client_ip(_fake_request("2001:db8::10")) == "2001:db8::10"

    # Garbage entries in TRUSTED_PROXY_IPS are ignored, valid ones still work.
    monkeypatch.setenv("TRUSTED_PROXY_IPS", "127.0.0.1, garbage-entry")
    assert get_client_ip(_fake_request("127.0.0.1", "203.0.113.50")) == "203.0.113.50"


def test_check_rate_limit_window_boundary_and_record_false_does_not_add():
    suffix = uuid4().hex[:10]
    key = f"hard-window-{suffix}"
    try:
        with Session(engine) as session:
            now = datetime.now(timezone.utc)
            session.add_all([
                RateLimitEvent(ip_address=key, created_at=now - timedelta(seconds=5))
                for _ in range(REQUEST_LIMIT - 1)
            ])
            # One hit just outside the window: must not count toward the limit.
            session.add(RateLimitEvent(
                ip_address=key, created_at=now - timedelta(seconds=WINDOW_SECONDS + 5),
            ))
            session.commit()

        # REQUEST_LIMIT-1 recent hits: next check records the REQUEST_LIMIT-th hit, not limited.
        assert check_rate_limit(key, limit=REQUEST_LIMIT) is False
        # Now at limit: limited, and a limited hit must not be recorded.
        assert check_rate_limit(key, limit=REQUEST_LIMIT) is True
        with Session(engine) as session:
            recent = session.exec(
                select(RateLimitEvent).where(RateLimitEvent.ip_address == key)
            ).all()
            assert len(recent) == REQUEST_LIMIT  # stale row pruned, no extra row added

        # record=False at limit: still limited, still no new row.
        assert check_rate_limit(key, limit=REQUEST_LIMIT, record=False) is True
        with Session(engine) as session:
            assert len(session.exec(
                select(RateLimitEvent).where(RateLimitEvent.ip_address == key)
            ).all()) == REQUEST_LIMIT

        # record=False below limit: not limited and nothing recorded.
        with Session(engine) as session:
            for ev in session.exec(
                select(RateLimitEvent).where(RateLimitEvent.ip_address == key)
            ).all():
                session.delete(ev)
            session.commit()
        assert check_rate_limit(key, limit=REQUEST_LIMIT, record=False) is False
        with Session(engine) as session:
            assert session.exec(
                select(RateLimitEvent).where(RateLimitEvent.ip_address == key)
            ).all() == []
    finally:
        with Session(engine) as session:
            for ev in session.exec(
                select(RateLimitEvent).where(RateLimitEvent.ip_address == key)
            ).all():
                session.delete(ev)
            session.commit()


def test_health_and_cors_production_origins_and_preflight(monkeypatch):
    # Helper-level: production drops localhost; explicit CORS_ORIGINS wins.
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    prod = _allowed_cors_origins()
    assert "https://fee-ease-react-green.vercel.app" in prod
    assert "http://localhost:5173" not in prod
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert "http://localhost:5173" in _allowed_cors_origins()
    monkeypatch.setenv("CORS_ORIGINS", "https://only.example.com")
    assert _allowed_cors_origins() == ["https://only.example.com"]
    monkeypatch.delenv("CORS_ORIGINS", raising=False)

    # Wire-level: preflight from the app's configured origin succeeds, evil origin does not.
    allowed = None
    for m in app.user_middleware:
        if m.cls.__name__ == "CORSMiddleware" and m.kwargs.get("allow_origins"):
            allowed = m.kwargs["allow_origins"][0]
            break
    assert allowed
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["database"] == "ok" and health.json()["status"] == "ok"

        ok_pre = client.options(
            "/api/students/",
            headers={"Origin": allowed, "Access-Control-Request-Method": "GET"},
        )
        assert ok_pre.status_code == 200
        assert ok_pre.headers.get("access-control-allow-origin") == allowed

        evil_pre = client.options(
            "/api/students/",
            headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
        )
        assert evil_pre.headers.get("access-control-allow-origin") != "https://evil.example.com"


def test_pagination_limit_edges_and_page_beyond_end():
    suffix = uuid4().hex[:10]
    school_id, _admin_id, headers = _make_admin(suffix)
    try:
        student_id = _add_student(school_id, suffix)
        fee_id = _add_fee(school_id, student_id)
        with Session(engine) as session:
            session.add(Payment(
                amount=1500, date_time="2027-04-05T10:00:00Z", fee_id=fee_id,
                student_id=student_id, school_id=school_id, status="SUCCESS",
            ))
            session.commit()

        with TestClient(app) as client:
            for url in ("/api/students/", "/api/payments/", "/api/fees/"):
                for bad_limit in (0, -1, 101):
                    assert client.get(url, params={"limit": bad_limit}, headers=headers).status_code == 422, (url, bad_limit)
                assert client.get(url, params={"page": 0}, headers=headers).status_code == 422
                assert client.get(url, params={"page": -1}, headers=headers).status_code == 422
                assert client.get(url, params={"limit": 100}, headers=headers).status_code == 200
                assert client.get(url, params={"limit": 1}, headers=headers).status_code == 200

            beyond = client.get("/api/payments/", params={"page": 999, "limit": 50}, headers=headers)
            assert beyond.status_code == 200
            assert beyond.json()["data"] == [] and beyond.json()["total"] == 1 and beyond.json()["page"] == 999

            beyond_students = client.get("/api/students/", params={"page": 999, "limit": 50}, headers=headers)
            assert beyond_students.status_code == 200
            assert beyond_students.json()["data"] == [] and beyond_students.json()["total"] == 1
    finally:
        _teardown_schools([school_id])


def test_search_percent_and_underscore_are_literal_not_ilike_wildcards():
    """Bug target: students.py builds ``%{search}%`` with no ESCAPE, so %/_ match anything."""
    suffix = uuid4().hex[:8]
    school_id, _admin_id, headers = _make_admin(suffix)
    literal_pct = _add_student(school_id, suffix, name=f"50%Off{suffix}")
    _add_student(school_id, suffix, name=f"500Off{suffix}")
    literal_us = _add_student(school_id, suffix, name=f"A_B{suffix}")
    _add_student(school_id, suffix, name=f"AXB{suffix}")
    try:
        with TestClient(app) as client:
            pct = client.get("/api/students/", params={"search": "%"}, headers=headers)
            assert pct.status_code == 200
            assert pct.json()["total"] == 1, pct.json()
            assert pct.json()["data"][0]["id"] == literal_pct

            us = client.get("/api/students/", params={"search": "_"}, headers=headers)
            assert us.status_code == 200
            assert us.json()["total"] == 1, us.json()
            assert us.json()["data"][0]["id"] == literal_us

            # Plain substring search still works after literal handling.
            plain = client.get("/api/students/", params={"search": suffix}, headers=headers)
            assert plain.json()["total"] == 4
    finally:
        _teardown_schools([school_id])
