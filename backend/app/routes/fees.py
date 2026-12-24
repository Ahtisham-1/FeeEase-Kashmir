from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from app.database import SessionDep
from app.models.fee import (
    AssignFeesPayload,
    FeeCreate,
    FeeObligation,
    FeeResponse,
    FeeUpdate,
)
from app.models.pagination import PaginatedResponse, escape_ilike_literal, paginate_query
from app.models.payment import Payment
from app.models.payment_order import PaymentOrder
from app.models.student import StudentBlueprint
from app.security import (
    CurrentUser,
    get_current_user,
    require_admin,
    require_non_empty_text,
    require_student_access,
)
from app.services.audit import extract_request_id, record_audit_log
from app.services.fee_state import FeeStatus, validate_fee_patch

router = APIRouter(
    prefix="/api/fees", tags=["Fees"], dependencies=[Depends(get_current_user)]
)


# -------- FEE OBLIGATION END POINTS ----------
@router.post("/", response_model=FeeResponse, dependencies=[Depends(require_admin)])
def create_fees(payload: FeeCreate, session: SessionDep, current_user: CurrentUser):
    if current_user.school_id is None:
        raise HTTPException(status_code=403, detail="Admin is not assigned to a school")
    student = session.exec(
        select(StudentBlueprint)
        .where(StudentBlueprint.id == payload.student_id)
        .with_for_update()
    ).first()
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    if not student.is_active:
        raise HTTPException(
            status_code=409, detail="Cannot assign fee to an archived student"
        )
    fee_data = payload.model_dump()
    fee_data["month"] = require_non_empty_text(payload.month, "Month")
    fee_data["fee_type"] = require_non_empty_text(payload.fee_type, "Fee type")
    fee_data["fee_status"] = "pending"
    fee = FeeObligation(**fee_data, school_id=student.school_id)
    session.add(fee)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Fee already exists for this student, month, year, and type",
        )
    session.refresh(fee)
    return fee


@router.get("/", response_model=PaginatedResponse[FeeResponse])
def read_all_fees(
    session: SessionDep,
    current_user: CurrentUser,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    month: str | None = Query(default=None),
    fee_status: FeeStatus | None = Query(default=None),
):
    if current_user.role == "admin":
        if current_user.school_id is None:
            return PaginatedResponse(total=0, page=page, limit=limit, data=[])
        statement = select(FeeObligation).where(
            FeeObligation.school_id == current_user.school_id
        )
    elif current_user.role == "parent":
        if not current_user.parent_id or current_user.school_id is None:
            return PaginatedResponse(total=0, page=page, limit=limit, data=[])
        statement = (
            select(FeeObligation)
            .join(StudentBlueprint)
            .where(
                FeeObligation.school_id == current_user.school_id,
                StudentBlueprint.school_id == current_user.school_id,
                StudentBlueprint.parent_id == current_user.parent_id,
            )
        )
    else:
        return PaginatedResponse(total=0, page=page, limit=limit, data=[])

    if month and month.strip():
        statement = statement.where(
            col(FeeObligation.month).ilike(
                escape_ilike_literal(month.strip()), escape="\\"
            )
        )
    if fee_status is not None:
        statement = statement.where(FeeObligation.fee_status == fee_status)
    statement = statement.order_by(col(FeeObligation.id))
    return paginate_query(session, statement, page, limit)


@router.get("/{fees_id}", response_model=FeeResponse)
def read_one_fees(
    fees_id: int, session: SessionDep, current_user: CurrentUser
) -> FeeObligation:
    feeobligation = session.get(FeeObligation, fees_id)
    if not feeobligation:
        raise HTTPException(status_code=404, detail="Fees detail not found")
    student = session.get(StudentBlueprint, feeobligation.student_id)
    if not student:
        raise HTTPException(404, detail="Student record not found")
    if (
        feeobligation.school_id != current_user.school_id
        or student.school_id != current_user.school_id
    ):
        raise HTTPException(status_code=404, detail="Fees detail not found")
    require_student_access(student, current_user)
    return feeobligation


@router.patch(
    "/{fees_id}", response_model=FeeResponse, dependencies=[Depends(require_admin)]
)
def update_fees(
    fees_id: int,
    feeobligation: FeeUpdate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    fee_db = session.exec(
        select(FeeObligation)
        .where(FeeObligation.id == fees_id)
        .with_for_update()
    ).first()
    if not fee_db or fee_db.school_id != current_user.school_id:
        raise HTTPException(
            status_code=404, detail="Fees detail not found to be updated"
        )
    fee_data = feeobligation.model_dump(exclude_unset=True, exclude_none=True)
    if fee_data.get("month") is not None:
        fee_data["month"] = require_non_empty_text(fee_data["month"], "Month")

    existing_payments = session.exec(
        select(Payment).where(
            Payment.fee_id == fees_id,
            Payment.school_id == current_user.school_id,
            Payment.status == "SUCCESS",
        )
    ).all()
    already_paid = sum(p.amount for p in existing_payments)
    next_amount, next_status = validate_fee_patch(
        current_status=fee_db.fee_status,
        current_amount=fee_db.fee_amount,
        already_paid=already_paid,
        requested_amount=fee_data.get("fee_amount"),
        requested_status=fee_data.get("fee_status"),
    )
    fee_data["fee_amount"] = next_amount
    fee_data["fee_status"] = next_status

    before_snapshot = {
        "fee_amount": fee_db.fee_amount,
        "fee_status": fee_db.fee_status,
        "month": fee_db.month,
        "academic_year": fee_db.academic_year,
        "fee_type": fee_db.fee_type,
    }
    fee_db.sqlmodel_update(fee_data)
    session.add(fee_db)
    if fee_db.id is not None:
        record_audit_log(
            session,
            school_id=fee_db.school_id,
            actor_user_id=current_user.id,
            action="fee.updated",
            entity_type="fee_obligation",
            entity_id=fee_db.id,
            before_data=before_snapshot,
            after_data={
                "fee_amount": fee_db.fee_amount,
                "fee_status": fee_db.fee_status,
                "month": fee_db.month,
                "academic_year": fee_db.academic_year,
                "fee_type": fee_db.fee_type,
            },
            request_id=extract_request_id(request),
        )
    session.commit()
    session.refresh(fee_db)
    return fee_db


@router.delete("/{fees_id}", dependencies=[Depends(require_admin)])
def delete_fees(
    fees_id: int, session: SessionDep, current_user: CurrentUser, request: Request
):
    feeobligation = session.exec(
        select(FeeObligation)
        .where(FeeObligation.id == fees_id)
        .with_for_update()
    ).first()
    if not feeobligation or feeobligation.school_id != current_user.school_id:
        raise HTTPException(
            status_code=404, detail="No Fees details found to be deleted"
        )
    existing_payment = session.exec(
        select(Payment).where(
            Payment.fee_id == fees_id,
            Payment.school_id == current_user.school_id,
        )
    ).first()
    existing_order = session.exec(
        select(PaymentOrder).where(
            PaymentOrder.fee_id == fees_id,
            PaymentOrder.school_id == current_user.school_id,
        )
    ).first()
    if existing_payment is not None or existing_order is not None:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete fee that already has payments or payment orders",
        )
    if feeobligation.id is not None:
        record_audit_log(
            session,
            school_id=feeobligation.school_id,
            actor_user_id=current_user.id,
            action="fee.deleted",
            entity_type="fee_obligation",
            entity_id=feeobligation.id,
            before_data={
                "student_id": feeobligation.student_id,
                "fee_amount": feeobligation.fee_amount,
                "month": feeobligation.month,
                "academic_year": feeobligation.academic_year,
                "fee_type": feeobligation.fee_type,
                "fee_status": feeobligation.fee_status,
            },
            request_id=extract_request_id(request),
        )
    session.delete(feeobligation)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete fee that already has payments or payment orders",
        )
    return {"Ok": True}


# ---------- ASSIGN FEES ENDPOINTS ----------
@router.post("/assign", dependencies=[Depends(require_admin)])
def assign_fees(
    payload: AssignFeesPayload, session: SessionDep, current_user: CurrentUser
):
    if current_user.school_id is None:
        raise HTTPException(status_code=403, detail="Admin is not assigned to a school")
    target_class = require_non_empty_text(payload.target_class, "Target class")
    target_month = require_non_empty_text(payload.target_month, "Target month")
    students = session.exec(
        select(StudentBlueprint).where(
            StudentBlueprint.grade == target_class,
            StudentBlueprint.school_id == current_user.school_id,
            StudentBlueprint.is_active == True,
        )
    ).all()
    if not students:
        raise HTTPException(status_code=404, detail="No students found in this class")

    student_ids = [s.id for s in students if s.id is not None]
    existing_fees = session.exec(
        select(FeeObligation).where(
            col(FeeObligation.student_id).in_(student_ids),
            FeeObligation.school_id == current_user.school_id,
            FeeObligation.academic_year == payload.academic_year,
        )
    ).all()
    target_month_lower = target_month.lower()
    if any(f.month.strip().lower() == target_month_lower for f in existing_fees):
        raise HTTPException(409, detail="Fees already assigned for this class")

    for x in students:
        if x.id is None:
            raise HTTPException(500, detail="Student record has no database ID")
        fee = FeeObligation(
            student_id=x.id,
            school_id=x.school_id,
            fee_amount=payload.assign_fees,
            month=target_month,
            academic_year=payload.academic_year,
            fee_type="tuition+transport" if x.has_transport else "tuition",
            fee_status="pending",
        )
        if x.has_transport:
            fee.fee_amount += x.transport_fee
        session.add(fee)
    try:
        session.commit()
        return {"message": "Fees assigned successfully", "count": len(students)}
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, detail="Fees already assigned for this class")
    except Exception:
        session.rollback()
        raise HTTPException(
            status_code=500, detail="Failed to assign fees due to a database error."
        )
