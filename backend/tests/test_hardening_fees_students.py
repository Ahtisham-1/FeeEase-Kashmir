"""Hardening tests for fees/students/parents business rules.

Targets: bulk-assign eligibility/duplicates, fee PATCH state machine,
delete guards (no cascade loss), promotion-as-grade-PATCH, phone dedupe,
pagination/search bounds. Secure behavior is asserted even where the
current code is known to fall short (see wildcard-search test).
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlmodel import Session, select

import app.routes.payments as payments_routes
from app.database import engine
from app.main import app
from app.models.audit_log import AuditLog
from app.models.fee import FeeObligation
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.payment_order import PaymentOrder
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User
from app.security import create_access_token


def _phone(seed: int) -> str:
    """Unique valid Indian mobile (+91 + 10 digits starting 7) from a seed."""
    return f"+91{7_000_000_000 + (seed % 999_999_999):010d}"


def _world(suffix: str, *, school_active: bool = True) -> tuple[int, dict]:
    """Create one school + admin; return (school_id, admin_headers)."""
    with Session(engine) as session:
        school = School(name=f"Hardening {suffix}", is_active=school_active)
        session.add(school)
        session.commit()
        session.refresh(school)
        assert school.id is not None
        school_id = school.id
        admin = User(
            email=f"hardening-{suffix}@example.com",
            hashed_password="not-used",
            role="admin",
            school_id=school_id,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
        headers = {"Authorization": f"Bearer {create_access_token({'sub': admin.email})}"}
    return school_id, headers


def _cleanup(school_id: int | None) -> None:
    if school_id is None:
        return
    with Session(engine) as session:
        # FK RESTRICT order: audit -> orders -> payments -> fees -> students
        # -> users -> parents -> school.
        for model in (
            AuditLog,
            PaymentOrder,
            Payment,
            FeeObligation,
            StudentBlueprint,
            User,
            ParentBlueprint,
        ):
            for row in session.exec(
                select(model).where(model.school_id == school_id)
            ).all():
                session.delete(row)
            session.flush()
        school = session.get(School, school_id)
        if school is not None:
            session.delete(school)
        session.commit()


def _add_student(
    session: Session,
    school_id: int,
    *,
    name: str,
    phone: str,
    grade: str,
    is_active: bool = True,
    parent_id: int | None = None,
    tuition_fee: int = 2000,
) -> StudentBlueprint:
    student = StudentBlueprint(
        student_name=name,
        phone=phone,
        grade=grade,
        tuition_fee=tuition_fee,
        is_active=is_active,
        parent_id=parent_id,
        school_id=school_id,
    )
    session.add(student)
    session.commit()
    session.refresh(student)
    assert student.id is not None
    return student


def _add_fee(
    session: Session,
    school_id: int,
    student_id: int,
    *,
    amount: int = 1000,
    month: str = "January",
    year: int = 2027,
    fee_type: str = "tuition",
    status: str = "pending",
) -> FeeObligation:
    fee = FeeObligation(
        student_id=student_id,
        school_id=school_id,
        fee_amount=amount,
        month=month,
        academic_year=year,
        fee_type=fee_type,
        fee_status=status,
    )
    session.add(fee)
    session.commit()
    session.refresh(fee)
    assert fee.id is not None
    return fee


def _add_payment(
    session: Session,
    school_id: int,
    *,
    fee_id: int,
    student_id: int,
    amount: int,
    status: str = "SUCCESS",
) -> Payment:
    payment = Payment(
        amount=amount,
        date_time="2027-01-05T10:00:00Z",
        fee_id=fee_id,
        student_id=student_id,
        school_id=school_id,
        status=status,
    )
    session.add(payment)
    session.commit()
    session.refresh(payment)
    assert payment.id is not None
    return payment


def _fees_of(student_id: int) -> list:
    with Session(engine) as session:
        return session.exec(
            select(FeeObligation).where(FeeObligation.student_id == student_id)
        ).all()


# ---------------- bulk assign ----------------


def test_bulk_assign_skips_archived_and_graduated_students():
    """Archived students and Class-12 graduates (grade='Graduated', archived)
    must never be billed; past rows survive graduation."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            active = _add_student(session, school_id, name="Active H1", phone=_phone(seed + 1), grade="H1")
            archived = _add_student(session, school_id, name="Archived H1", phone=_phone(seed + 2), grade="H1", is_active=False)
            senior = _add_student(session, school_id, name="Senior", phone=_phone(seed + 3), grade="12")
            stayer = _add_student(session, school_id, name="Stayer 12", phone=_phone(seed + 4), grade="12")
            march_fee = _add_fee(session, school_id, senior.id, month="March", status="paid")
            _add_payment(session, school_id, fee_id=march_fee.id, student_id=senior.id, amount=1000)
            ids = (active.id, archived.id, senior.id, stayer.id, march_fee.id)

        with TestClient(app) as client:
            res = client.post("/api/fees/assign", headers=headers, json={
                "target_class": "H1", "target_month": "April",
                "assign_fees": 1000, "academic_year": 2027})
            assert res.status_code == 200
            assert res.json()["count"] == 1  # archived student skipped
            assert _fees_of(ids[1]) == []

            # Graduate the senior: grade change + archive (no Graduated enum exists).
            grad = client.patch(f"/api/students/{ids[2]}", headers=headers,
                                 json={"grade": "Graduated", "is_active": False})
            assert grad.status_code == 200

            res = client.post("/api/fees/assign", headers=headers, json={
                "target_class": "12", "target_month": "April",
                "assign_fees": 1000, "academic_year": 2027})
            assert res.status_code == 200
            assert res.json()["count"] == 1  # only the stayer; graduate not billed as Class 12
            assert [f.month for f in _fees_of(ids[2])] == ["March"]  # history intact

            # Nobody active in "Graduated" -> 404, and single-fee create -> 409.
            assert client.post("/api/fees/assign", headers=headers, json={
                "target_class": "Graduated", "target_month": "May",
                "assign_fees": 1000, "academic_year": 2027}).status_code == 404
            assert client.post("/api/fees/", headers=headers, json={
                "student_id": ids[2], "fee_amount": 1000, "month": "May",
                "academic_year": 2027, "fee_type": "tuition"}).status_code == 409
    finally:
        _cleanup(school_id)


def test_bulk_assign_duplicate_month_year_rejected_sequential_and_concurrent():
    """Re-assigning the same month/year to a class is 409 -- sequentially,
    case/whitespace-insensitively, and under a concurrent race (no 500s,
    no duplicate rows)."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            s1 = _add_student(session, school_id, name="Dup One", phone=_phone(seed + 1), grade="H2")
            s2 = _add_student(session, school_id, name="Dup Two", phone=_phone(seed + 2), grade="H2")
            ids = (s1.id, s2.id)

        with TestClient(app) as client:
            payload = {"target_class": "H2", "target_month": "March",
                       "assign_fees": 1000, "academic_year": 2027}
            assert client.post("/api/fees/assign", headers=headers, json=payload).status_code == 200
            assert client.post("/api/fees/assign", headers=headers, json=payload).status_code == 409
            variant = {**payload, "target_month": "  MARCH "}
            assert client.post("/api/fees/assign", headers=headers, json=variant).status_code == 409
            # Different academic year is a different billing cycle -> allowed.
            assert client.post("/api/fees/assign", headers=headers, json={
                **payload, "academic_year": 2028}).status_code == 200

            # Concurrent assign of a fresh month: exactly one winner.
            race = {"target_class": "H2", "target_month": "June",
                    "assign_fees": 1000, "academic_year": 2027}
            barrier = Barrier(2)

            def _assign() -> int:
                barrier.wait(timeout=30)
                return client.post("/api/fees/assign", headers=headers, json=race).status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(_assign)
                second = pool.submit(_assign)
                statuses = sorted([first.result(), second.result()])
            assert statuses == [200, 409], statuses
            june = [f for sid in ids for f in _fees_of(sid) if f.month == "June"]
            assert len(june) == 2  # one fee per student, no duplicates
    finally:
        _cleanup(school_id)


def test_fee_payloads_reject_nonpositive_amounts_and_extra_fields():
    """amount<=0 and unknown/privileged DTO fields are 422 before any write."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            student = _add_student(session, school_id, name="Payload Kid", phone=_phone(seed + 1), grade="H3")
            student_id = student.id

        with TestClient(app) as client:
            base = {"target_class": "H3", "target_month": "April", "academic_year": 2027}
            for bad_amount in (0, -500):
                assert client.post("/api/fees/assign", headers=headers,
                                   json={**base, "assign_fees": bad_amount}).status_code == 422
            assert client.post("/api/fees/assign", headers=headers, json={
                **base, "assign_fees": 1000, "school_id": school_id}).status_code == 422
            assert client.post("/api/fees/assign", headers=headers, json={
                **base, "assign_fees": 1000, "fee_status": "paid"}).status_code == 422

            fee_base = {"student_id": student_id, "month": "April",
                        "academic_year": 2027, "fee_type": "tuition"}
            for bad_amount in (0, -1):
                assert client.post("/api/fees/", headers=headers,
                                   json={**fee_base, "fee_amount": bad_amount}).status_code == 422
            assert client.post("/api/fees/", headers=headers, json={
                **fee_base, "fee_amount": 1000, "school_id": school_id}).status_code == 422
            assert _fees_of(student_id) == []  # nothing leaked through

            # A valid fee, then PATCH-side guards on the same fields.
            created = client.post("/api/fees/", headers=headers, json={**fee_base, "fee_amount": 1000})
            assert created.status_code == 200
            fee_id = created.json()["id"]
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"fee_amount": 0}).status_code == 422
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"school_id": school_id}).status_code == 422
    finally:
        _cleanup(school_id)


def test_single_fee_create_archived_student_and_exact_duplicate_key():
    """POST /api/fees/: archived -> 409; exact (student, month, year, type)
    duplicate -> 409; differing type or year -> 200 (unique-key granularity)."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            archived = _add_student(session, school_id, name="Archived Kid", phone=_phone(seed + 1), grade="4", is_active=False)
            active = _add_student(session, school_id, name="Active Kid", phone=_phone(seed + 2), grade="4")
            ids = (archived.id, active.id)

        with TestClient(app) as client:
            assert client.post("/api/fees/", headers=headers, json={
                "student_id": ids[0], "fee_amount": 1000, "month": "May",
                "academic_year": 2027, "fee_type": "tuition"}).status_code == 409

            payload = {"student_id": ids[1], "fee_amount": 1000, "month": "May",
                       "academic_year": 2027, "fee_type": "tuition"}
            assert client.post("/api/fees/", headers=headers, json=payload).status_code == 200
            assert client.post("/api/fees/", headers=headers, json=payload).status_code == 409
            assert client.post("/api/fees/", headers=headers,
                               json={**payload, "fee_type": "tuition+transport"}).status_code == 200
            assert client.post("/api/fees/", headers=headers,
                               json={**payload, "academic_year": 2028}).status_code == 200
            assert len(_fees_of(ids[1])) == 3
    finally:
        _cleanup(school_id)


def test_inactive_school_admin_is_rejected_on_fee_and_student_writes():
    """An admin whose school is inactive gets 403 from get_current_user on
    every endpoint -- no billing can leak into a deactivated school."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix, school_active=False)
    try:
        with Session(engine) as session:
            student = _add_student(session, school_id, name="Inactive Kid", phone=_phone(seed + 1), grade="5")
            student_id = student.id

        with TestClient(app) as client:
            assert client.get("/api/students/", headers=headers).status_code == 403
            assert client.post("/api/fees/assign", headers=headers, json={
                "target_class": "5", "target_month": "April",
                "assign_fees": 1000, "academic_year": 2027}).status_code == 403
            assert client.post("/api/fees/", headers=headers, json={
                "student_id": student_id, "fee_amount": 1000, "month": "April",
                "academic_year": 2027, "fee_type": "tuition"}).status_code == 403
            assert _fees_of(student_id) == []
    finally:
        _cleanup(school_id)


# ---------------- fee PATCH state machine ----------------


def test_fee_patch_below_already_paid_and_contradictory_status_rejected():
    """PATCH cannot lower fee_amount below SUCCESS total, force a status that
    contradicts the payment balance, or cancel a fee with payments."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            student = _add_student(session, school_id, name="Patch Kid", phone=_phone(seed + 1), grade="6")
            fee = _add_fee(session, school_id, student.id, amount=1000, month="January", status="partially_paid")
            _add_payment(session, school_id, fee_id=fee.id, student_id=student.id, amount=600)
            fee_id = fee.id

        with TestClient(app) as client:
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"fee_amount": 500}).status_code == 409
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"fee_status": "paid"}).status_code == 409
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"fee_status": "pending"}).status_code == 409
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"fee_status": "cancelled"}).status_code == 409
            assert client.patch(f"/api/fees/{fee_id}", headers=headers,
                                json={"fee_amount": 1200, "fee_status": "paid"}).status_code == 409

            with Session(engine) as session:
                saved = session.get(FeeObligation, fee_id)
                assert saved is not None
                assert (saved.fee_amount, saved.fee_status) == (1000, "partially_paid")

            # Raising the amount without a status claim: derived status holds.
            ok = client.patch(f"/api/fees/{fee_id}", headers=headers, json={"fee_amount": 1200})
            assert ok.status_code == 200
            assert ok.json()["fee_amount"] == 1200
            assert ok.json()["fee_status"] == "partially_paid"

            # Lowering exactly to the paid total flips derived status to paid.
            ok = client.patch(f"/api/fees/{fee_id}", headers=headers, json={"fee_amount": 600})
            assert ok.status_code == 200
            assert ok.json()["fee_status"] == "paid"
    finally:
        _cleanup(school_id)


def test_fee_patch_on_paid_and_cancelled_fees_is_frozen():
    """Terminal fees (paid/cancelled): amount and status changes are 409;
    re-sending identical values is a harmless no-op."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            student = _add_student(session, school_id, name="Frozen Kid", phone=_phone(seed + 1), grade="7")
            paid_fee = _add_fee(session, school_id, student.id, amount=1000, month="January", status="paid")
            _add_payment(session, school_id, fee_id=paid_fee.id, student_id=student.id, amount=1000)
            open_fee = _add_fee(session, school_id, student.id, amount=800, month="February")
            ids = (paid_fee.id, open_fee.id)

        with TestClient(app) as client:
            assert client.patch(f"/api/fees/{ids[0]}", headers=headers,
                                json={"fee_amount": 2000}).status_code == 409
            assert client.patch(f"/api/fees/{ids[0]}", headers=headers,
                                json={"fee_status": "pending"}).status_code == 409
            noop = client.patch(f"/api/fees/{ids[0]}", headers=headers,
                                json={"fee_amount": 1000, "fee_status": "paid"})
            assert noop.status_code == 200
            assert noop.json()["fee_status"] == "paid"

            cancelled = client.patch(f"/api/fees/{ids[1]}", headers=headers,
                                     json={"fee_status": "cancelled"})
            assert cancelled.status_code == 200
            assert client.patch(f"/api/fees/{ids[1]}", headers=headers,
                                json={"fee_amount": 900}).status_code == 409
            assert client.patch(f"/api/fees/{ids[1]}", headers=headers,
                                json={"fee_status": "pending"}).status_code == 409
    finally:
        _cleanup(school_id)


# ---------------- deletes ----------------


def test_delete_fee_with_payment_or_order_conflicts_clean_fee_deletes(monkeypatch):
    """DELETE fee with a SUCCESS payment or a PaymentOrder -> 409 (not 500),
    rows intact; a clean pending fee deletes."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            student = _add_student(session, school_id, name="Delete Fee Kid", phone=_phone(seed + 1), grade="8")
            paid_fee = _add_fee(session, school_id, student.id, month="January", status="paid")
            payment = _add_payment(session, school_id, fee_id=paid_fee.id, student_id=student.id, amount=1000)
            order_fee = _add_fee(session, school_id, student.id, month="February")
            clean_fee = _add_fee(session, school_id, student.id, month="March")
            ids = (paid_fee.id, payment.id, order_fee.id, clean_fee.id)

        monkeypatch.setattr(
            "app.routes.payments.create_order",
            lambda amount_paise, receipt=None, notes=None: f"order_fake_{uuid4().hex[:16]}",
        )
        assert payments_routes.create_order is not None

        with TestClient(app) as client:
            assert client.delete(f"/api/fees/{ids[0]}", headers=headers).status_code == 409

            order_res = client.post("/api/payments/orders", headers=headers,
                                    json={"fee_id": ids[2]})
            assert order_res.status_code == 200, order_res.text
            assert client.delete(f"/api/fees/{ids[2]}", headers=headers).status_code == 409

            assert client.delete(f"/api/fees/{ids[3]}", headers=headers).status_code == 200
            assert client.get(f"/api/fees/{ids[3]}", headers=headers).status_code == 404

            with Session(engine) as session:
                assert session.get(FeeObligation, ids[0]) is not None
                assert session.get(Payment, ids[1]) is not None
                assert session.get(FeeObligation, ids[2]) is not None
                assert session.exec(
                    select(PaymentOrder).where(PaymentOrder.fee_id == ids[2])
                ).first() is not None
    finally:
        _cleanup(school_id)


def test_delete_student_with_fee_or_payment_conflicts_no_cascade_loss():
    """DELETE student with any fee/payment -> 409 and every row survives
    (RESTRICT, never cascade); a fee-free student deletes cleanly."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            with_fee = _add_student(session, school_id, name="Fee Kid", phone=_phone(seed + 1), grade="9")
            fee = _add_fee(session, school_id, with_fee.id, month="January")
            with_payment = _add_student(session, school_id, name="Paid Kid", phone=_phone(seed + 2), grade="9")
            paid_fee = _add_fee(session, school_id, with_payment.id, month="January", status="paid")
            payment = _add_payment(session, school_id, fee_id=paid_fee.id, student_id=with_payment.id, amount=1000)
            clean = _add_student(session, school_id, name="Clean Kid", phone=_phone(seed + 3), grade="9")
            ids = (with_fee.id, fee.id, with_payment.id, paid_fee.id, payment.id, clean.id)

        with TestClient(app) as client:
            assert client.delete(f"/api/students/{ids[0]}", headers=headers).status_code == 409
            assert client.delete(f"/api/students/{ids[2]}", headers=headers).status_code == 409

            with Session(engine) as session:
                for model, row_id in (
                    (StudentBlueprint, ids[0]), (FeeObligation, ids[1]),
                    (StudentBlueprint, ids[2]), (FeeObligation, ids[3]),
                    (Payment, ids[4]),
                ):
                    assert session.get(model, row_id) is not None

            assert client.delete(f"/api/students/{ids[5]}", headers=headers).status_code == 200
            assert client.get(f"/api/students/{ids[5]}", headers=headers).status_code == 404
    finally:
        _cleanup(school_id)


def test_delete_parent_blocked_by_student_and_by_user_link():
    """DELETE parent -> 409 when a student references it, and separately
    when only a User.parent_id references it; unreferenced parent deletes."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            with_student = ParentBlueprint(name="Has Student", phone=_phone(seed + 1), school_id=school_id)
            with_user = ParentBlueprint(name="Has User", phone=_phone(seed + 2), school_id=school_id)
            clean_parent = ParentBlueprint(name="Clean Parent", phone=_phone(seed + 3), school_id=school_id)
            session.add_all([with_student, with_user, clean_parent])
            session.commit()
            for row in (with_student, with_user, clean_parent):
                session.refresh(row)
            _add_student(session, school_id, name="Linked Kid", phone=_phone(seed + 1),
                         grade="3", parent_id=with_student.id)
            session.add(User(
                email=f"hardening-linked-{suffix}@example.com",
                hashed_password="not-used", role="parent",
                parent_id=with_user.id, school_id=school_id,
            ))
            session.commit()
            ids = (with_student.id, with_user.id, clean_parent.id)

        with TestClient(app) as client:
            assert client.delete(f"/api/parents/{ids[0]}", headers=headers).status_code == 409
            assert client.delete(f"/api/parents/{ids[1]}", headers=headers).status_code == 409
            assert client.delete(f"/api/parents/{ids[2]}", headers=headers).status_code == 200
            with Session(engine) as session:
                assert session.get(ParentBlueprint, ids[0]) is not None
                assert session.get(ParentBlueprint, ids[1]) is not None
    finally:
        _cleanup(school_id)


# ---------------- promotion ----------------


def test_promote_same_grade_noop_and_archived_promotion_never_rebills():
    """Promotion is a grade PATCH: same-grade PATCH is a 200 no-op, blank
    grade is 400, archived students keep their flag/history and stay
    excluded from bulk billing in the new grade."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            active = _add_student(session, school_id, name="Mover", phone=_phone(seed + 1), grade="4")
            archived = _add_student(session, school_id, name="Archived Mover", phone=_phone(seed + 2), grade="4", is_active=False)
            past = _add_fee(session, school_id, archived.id, month="March", status="paid")
            _add_payment(session, school_id, fee_id=past.id, student_id=archived.id, amount=1000)
            ids = (active.id, archived.id)

        with TestClient(app) as client:
            same = client.patch(f"/api/students/{ids[0]}", headers=headers, json={"grade": "4"})
            assert same.status_code == 200
            assert same.json()["grade"] == "4"
            assert client.patch(f"/api/students/{ids[0]}", headers=headers,
                                json={"grade": "   "}).status_code == 400

            moved = client.patch(f"/api/students/{ids[1]}", headers=headers, json={"grade": "5"})
            assert moved.status_code == 200
            assert moved.json()["grade"] == "5"
            assert moved.json()["is_active"] is False  # promotion does not resurrect

            res = client.post("/api/fees/assign", headers=headers, json={
                "target_class": "5", "target_month": "April",
                "assign_fees": 1000, "academic_year": 2027})
            assert res.status_code == 404  # no active Class-5 student to bill
            assert [f.month for f in _fees_of(ids[1])] == ["March"]  # history preserved
    finally:
        _cleanup(school_id)


# ---------------- phone identity ----------------


def test_parent_phone_dedupes_sequential_and_concurrent_student_phone_shared():
    """Parent (school, phone) is unique: reformatted duplicates and a
    concurrent race return the SAME parent, one row only. Student phone has
    no unique constraint (siblings share the parent phone) -- both create."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    race_phone = _phone(seed + 50)
    try:
        with TestClient(app) as client:
            phone = _phone(seed + 1)
            first = client.post("/api/parents/", headers=headers,
                                json={"name": "First", "phone": phone})
            assert first.status_code == 200
            # Same national number, different formatting -> same parent row.
            reformatted = client.post("/api/parents/", headers=headers, json={
                "name": "Duplicate Spelling", "phone": f"91 {phone[3:6]} {phone[6:]}"})
            assert reformatted.status_code == 200
            assert reformatted.json()["id"] == first.json()["id"]

            barrier = Barrier(2)

            def _create_parent() -> int:
                barrier.wait(timeout=30)
                res = client.post("/api/parents/", headers=headers,
                                  json={"name": "Racer", "phone": race_phone})
                assert res.status_code == 200
                return res.json()["id"]

            with ThreadPoolExecutor(max_workers=2) as pool:
                first = pool.submit(_create_parent)
                second = pool.submit(_create_parent)
                race_ids = [first.result(), second.result()]
            assert race_ids[0] == race_ids[1]

            with Session(engine) as session:
                rows = session.exec(select(ParentBlueprint).where(
                    ParentBlueprint.school_id == school_id,
                    ParentBlueprint.phone == phone)).all()
                assert len(rows) == 1
                race_rows = session.exec(select(ParentBlueprint).where(
                    ParentBlueprint.school_id == school_id,
                    ParentBlueprint.phone == race_phone)).all()
                assert len(race_rows) == 1

            # Students: no phone uniqueness in model/service -- documented gap.
            for name in ("Sibling One", "Sibling Two"):
                res = client.post("/api/students/", headers=headers, json={
                    "student_name": name, "phone": phone,
                    "grade": "2", "tuition_fee": 1000})
                assert res.status_code == 200
    finally:
        _cleanup(school_id)


# ---------------- pagination / search ----------------


def test_pagination_bounds_and_search_edges_on_students_and_fees():
    """page/limit outside [1..], limit>100 -> 422; limit=1 boundary works;
    search is case/whitespace-insensitive incl. unicode; totals honor filters."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            ali = _add_student(session, school_id, name="Ali Khan", phone=_phone(seed + 1), grade="4")
            sara = _add_student(session, school_id, name="Sara Khan", phone=_phone(seed + 2), grade="4")
            jose = _add_student(session, school_id, name="José Niño", phone=_phone(seed + 3), grade="4")
            _add_fee(session, school_id, ali.id, month="April")
            _add_fee(session, school_id, sara.id, month="April")
            _add_fee(session, school_id, jose.id, month="May")
            ids = (ali.id, sara.id, jose.id)

        with TestClient(app) as client:
            for query in ("page=0", "page=-1", "limit=0", "limit=-5", "limit=101"):
                assert client.get(f"/api/students/?{query}", headers=headers).status_code == 422, query
                assert client.get(f"/api/fees/?{query}", headers=headers).status_code == 422, query

            page1 = client.get("/api/students/?page=1&limit=1", headers=headers)
            assert page1.status_code == 200
            assert page1.json()["total"] == 3
            assert len(page1.json()["data"]) == 1
            page2 = client.get("/api/students/?page=2&limit=1", headers=headers)
            assert page2.json()["data"][0]["id"] != page1.json()["data"][0]["id"]
            beyond = client.get("/api/students/?page=99&limit=1", headers=headers)
            assert beyond.json()["total"] == 3 and beyond.json()["data"] == []

            for term, expected in (("ali", 1), ("ALI", 1), ("  ali  ", 1),
                                   ("khan", 2), ("josé", 1), ("JOSÉ", 1)):
                res = client.get(f"/api/students/?search={term}", headers=headers)
                assert res.status_code == 200
                assert res.json()["total"] == expected, term
            # Blank search = no filter.
            assert client.get("/api/students/?search=%20%20%20",
                              headers=headers).json()["total"] == 3
            # Filtered total stays correct under limit=1 paging.
            filtered = client.get("/api/students/?search=khan&page=2&limit=1", headers=headers)
            assert filtered.json()["total"] == 2 and len(filtered.json()["data"]) == 1

            april = client.get("/api/fees/?month=APRIL", headers=headers)
            assert april.json()["total"] == 2
            padded = client.get("/api/fees/?month=%20april%20", headers=headers)
            assert padded.json()["total"] == 2
            pending = client.get("/api/fees/?month=april&fee_status=pending&limit=1&page=2",
                                 headers=headers)
            assert pending.json()["total"] == 2 and len(pending.json()["data"]) == 1
    finally:
        _cleanup(school_id)


def test_search_wildcards_are_treated_literally_not_as_like_patterns():
    """SECURE expectation: '%'/'_' in search or month filters are literals.
    Current routes embed raw input in ILIKE patterns, so '%' matches every
    row -- this test catches that wildcard-injection bug."""
    suffix = uuid4().hex
    seed = int(suffix[:8], 16)
    school_id, headers = _world(suffix)
    try:
        with Session(engine) as session:
            student = _add_student(session, school_id, name="Plain Kid", phone=_phone(seed + 1), grade="4")
            _add_fee(session, school_id, student.id, month="April")
            session.add(ParentBlueprint(name="Plain Parent", phone=_phone(seed + 2), school_id=school_id))
            session.commit()

        with TestClient(app) as client:
            for path in ("/api/students/?search=%25",
                         "/api/students/?search=_",
                         "/api/parents/?search=%25",
                         "/api/fees/?month=%25"):
                res = client.get(path, headers=headers)
                assert res.status_code == 200
                assert res.json()["total"] == 0, path
    finally:
        _cleanup(school_id)
