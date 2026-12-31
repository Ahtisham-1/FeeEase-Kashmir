from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from app.database import SessionDep
from app.models.fee import FeeObligation, FeeResponse
from app.models.pagination import (
    PaginatedResponse,
    escape_ilike_literal,
    paginate_query,
)
from app.models.parent import ParentBlueprint
from app.models.payment import Payment
from app.models.student import StudentBlueprint, StudentCreate, StudentUpdate
from app.security import (
    CurrentUser,
    get_authorized_student,
    get_current_user,
    normalize_phone_or_400,
    require_admin,
    require_non_empty_text,
)
from app.services.audit import extract_request_id, record_audit_log

router = APIRouter(
    prefix="/api/students", tags=["Students"], dependencies=[Depends(get_current_user)]
)


# ------------- Student Endpoints------------
@router.get("/", response_model=PaginatedResponse[StudentBlueprint])
def read_students(
    session: SessionDep,
    current_user: CurrentUser,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    search: str | None = Query(default=None),
):
    if current_user.role == "admin":
        if current_user.school_id is None:
            return PaginatedResponse(total=0, page=page, limit=limit, data=[])
        statement = select(StudentBlueprint).where(
            StudentBlueprint.school_id == current_user.school_id
        )
    elif current_user.role == "parent":
        if not current_user.parent_id or current_user.school_id is None:
            return PaginatedResponse(total=0, page=page, limit=limit, data=[])
        statement = select(StudentBlueprint).where(
            StudentBlueprint.parent_id == current_user.parent_id,
            StudentBlueprint.school_id == current_user.school_id,
        )
    else:
        return PaginatedResponse(total=0, page=page, limit=limit, data=[])

    if search and search.strip():
        pattern = f"%{escape_ilike_literal(search.strip())}%"
        statement = statement.where(
            col(StudentBlueprint.student_name).ilike(pattern, escape="\\")
            | col(StudentBlueprint.phone).ilike(pattern, escape="\\")
        )
    statement = statement.order_by(col(StudentBlueprint.id))
    return paginate_query(session, statement, page, limit)


def _ensure_active_parent(
    parent_id: int, school_id: int, session: SessionDep
) -> None:
    parent = session.get(ParentBlueprint, parent_id)
    if not parent or parent.school_id != school_id:
        raise HTTPException(status_code=404, detail="Parent not found")
    if not parent.is_active:
        raise HTTPException(
            status_code=409, detail="Cannot link student to an archived parent"
        )


@router.post(
    "/", response_model=StudentBlueprint, dependencies=[Depends(require_admin)]
)
def create_student(
    payload: StudentCreate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    if current_user.school_id is None:
        raise HTTPException(403, detail="Admin not assigned to a school")
    if payload.parent_id is not None:
        _ensure_active_parent(payload.parent_id, current_user.school_id, session)
    student_data = payload.model_dump()
    student_data["student_name"] = require_non_empty_text(
        payload.student_name, "Student name"
    )
    student_data["grade"] = require_non_empty_text(payload.grade, "Grade")
    student_data["phone"] = normalize_phone_or_400(payload.phone)
    student = StudentBlueprint(**student_data, school_id=current_user.school_id)
    # Put it in the cart
    session.add(student)
    session.flush()
    if student.id is not None:
        record_audit_log(
            session,
            school_id=current_user.school_id,
            actor_user_id=current_user.id,
            action="student.created",
            entity_type="student",
            entity_id=student.id,
            after_data={
                "student_name": student.student_name,
                "phone": student.phone,
                "grade": student.grade,
                "parent_id": student.parent_id,
                "tuition_fee": student.tuition_fee,
                "transport_fee": student.transport_fee,
                "is_active": student.is_active,
            },
            request_id=extract_request_id(request),
        )
    # Hit "save"
    session.commit()
    # Get the new id from PostgreSQL
    session.refresh(student)
    # Send it back to the frontend
    return student


@router.get("/{student_id}", response_model=StudentBlueprint)
def read_one_student(
    student_id: int, session: SessionDep, current_user: CurrentUser
) -> StudentBlueprint:
    return get_authorized_student(student_id, session, current_user)


@router.patch(
    "/{student_id}",
    response_model=StudentBlueprint,
    dependencies=[Depends(require_admin)],
)
def update_student(
    student_id: int,
    student: StudentUpdate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    student_db = session.exec(
        select(StudentBlueprint)
        .where(StudentBlueprint.id == student_id)
        .with_for_update()
    ).first()
    if not student_db or student_db.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    was_active = student_db.is_active
    student_data = student.model_dump(exclude_unset=True, exclude_none=True)
    if student_data.get("student_name") is not None:
        student_data["student_name"] = require_non_empty_text(
            student_data["student_name"], "Student name"
        )
    if student_data.get("grade") is not None:
        student_data["grade"] = require_non_empty_text(student_data["grade"], "Grade")
    if student_data.get("phone") is not None:
        student_data["phone"] = normalize_phone_or_400(student_data["phone"])
    if student_data.get("parent_id") is not None:
        assert current_user.school_id is not None
        _ensure_active_parent(
            student_data["parent_id"], current_user.school_id, session
        )
    student_db.sqlmodel_update(student_data)
    session.add(student_db)
    if student_db.id is not None and student_db.is_active != was_active:
        record_audit_log(
            session,
            school_id=student_db.school_id,
            actor_user_id=current_user.id,
            action="student.archived" if not student_db.is_active else "student.restored",
            entity_type="student",
            entity_id=student_db.id,
            before_data={"is_active": was_active},
            after_data={"is_active": student_db.is_active},
            request_id=extract_request_id(request),
        )
    session.commit()
    session.refresh(student_db)
    return student_db


@router.delete("/{student_id}", dependencies=[Depends(require_admin)])
def delete_student(
    student_id: int, session: SessionDep, current_user: CurrentUser, request: Request
):
    student = session.exec(
        select(StudentBlueprint)
        .where(StudentBlueprint.id == student_id)
        .with_for_update()
    ).first()
    if not student or student.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Item not found to be deleted")
    has_fee = session.exec(
        select(FeeObligation).where(
            FeeObligation.student_id == student_id,
            FeeObligation.school_id == current_user.school_id,
        )
    ).first()
    has_payment = session.exec(
        select(Payment).where(
            Payment.student_id == student_id,
            Payment.school_id == current_user.school_id,
        )
    ).first()
    if has_fee is not None or has_payment is not None:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete student with existing fee obligations or payments",
        )
    if student.id is not None:
        record_audit_log(
            session,
            school_id=student.school_id,
            actor_user_id=current_user.id,
            action="student.deleted",
            entity_type="student",
            entity_id=student.id,
            before_data={
                "student_name": student.student_name,
                "phone": student.phone,
                "grade": student.grade,
                "parent_id": student.parent_id,
                "is_active": student.is_active,
            },
            request_id=extract_request_id(request),
        )
    session.delete(student)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete student with existing fee obligations or payments",
        )
    return {"Ok": True}


@router.get("/student/{student_id}", response_model=list[FeeResponse])
def read_student_fees(student_id: int, session: SessionDep, current_user: CurrentUser):
    get_authorized_student(student_id, session, current_user)
    fees = session.exec(
        select(FeeObligation)
        .where(
            FeeObligation.student_id == student_id,
            FeeObligation.school_id == current_user.school_id,
        )
        .order_by(col(FeeObligation.id))
    ).all()
    return fees
