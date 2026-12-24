from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, select

from app.database import SessionDep
from app.models.pagination import PaginatedResponse, escape_ilike_literal, paginate_query
from app.models.parent import ParentBlueprint, ParentUpdate, ParentCreate
from app.models.student import StudentBlueprint
from app.models.user import User
from app.security import (
    CurrentUser,
    normalize_phone_or_400,
    require_admin,
    require_non_empty_text,
)
from app.services.audit import extract_request_id, record_audit_log

router = APIRouter(
    prefix="/api/parents", tags=["Parents"], dependencies=[Depends(require_admin)]
)


# ------------ PARENT ENDPOINTS -----------
@router.post("/", response_model=ParentBlueprint)
def create_parent(
    payload: ParentCreate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    name = require_non_empty_text(payload.name, "Parent name")
    phone = normalize_phone_or_400(payload.phone)
    if current_user.school_id is None:
        raise HTTPException(status_code=403, detail="Admin is not assigned to a school")
    existing_parent = session.exec(
        select(ParentBlueprint).where(
            ParentBlueprint.phone == phone,
            ParentBlueprint.school_id == current_user.school_id,
        )
    ).first()
    if existing_parent:
        return existing_parent
    parent = ParentBlueprint(
        name=name, phone=phone, school_id=current_user.school_id
    )
    session.add(parent)
    try:
        session.flush()
        if parent.id is not None:
            record_audit_log(
                session,
                school_id=current_user.school_id,
                actor_user_id=current_user.id,
                action="parent.created",
                entity_type="parent",
                entity_id=parent.id,
                after_data={
                    "name": parent.name,
                    "phone": parent.phone,
                    "is_active": parent.is_active,
                },
                request_id=extract_request_id(request),
            )
        session.commit()
    except IntegrityError:
        session.rollback()
        existing_parent = session.exec(
            select(ParentBlueprint).where(
                ParentBlueprint.phone == phone,
                ParentBlueprint.school_id == current_user.school_id,
            )
        ).first()
        if existing_parent:
            return existing_parent
        raise HTTPException(
            status_code=409,
            detail="Another parent with this phone already exists",
        )
    session.refresh(parent)
    return parent


@router.get("/", response_model=PaginatedResponse[ParentBlueprint])
def read_all_parents(
    session: SessionDep,
    current_user: CurrentUser,
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=50, ge=1, le=100),
    search: str | None = Query(default=None),
):
    if current_user.school_id is None:
        return PaginatedResponse(total=0, page=page, limit=limit, data=[])
    statement = select(ParentBlueprint).where(
        ParentBlueprint.school_id == current_user.school_id
    )
    if search and search.strip():
        pattern = f"%{escape_ilike_literal(search.strip())}%"
        statement = statement.where(
            col(ParentBlueprint.name).ilike(pattern, escape="\\")
            | col(ParentBlueprint.phone).ilike(pattern, escape="\\")
        )
    statement = statement.order_by(col(ParentBlueprint.id))
    return paginate_query(session, statement, page, limit)


@router.get("/{parent_id}", response_model=ParentBlueprint)
def read_one_parent(
    parent_id: int, session: SessionDep, current_user: CurrentUser
) -> ParentBlueprint:
    parent = session.get(ParentBlueprint, parent_id)
    if not parent or parent.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Parent not found")
    return parent


@router.delete("/{parent_id}")
def delete_parent(
    parent_id: int, session: SessionDep, current_user: CurrentUser, request: Request
):
    parent = session.exec(
        select(ParentBlueprint)
        .where(ParentBlueprint.id == parent_id)
        .with_for_update()
    ).first()
    if not parent or parent.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Parent not found to be deleted")
    has_student = session.exec(
        select(StudentBlueprint).where(
            StudentBlueprint.parent_id == parent_id,
            StudentBlueprint.school_id == current_user.school_id,
        )
    ).first()
    if has_student is not None:
        raise HTTPException(
            status_code=409, detail="Cannot delete parent. Remove their students first."
        )
    has_user = session.exec(
        select(User).where(User.parent_id == parent_id)
    ).first()
    if has_user is not None:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete parent linked to a user account.",
        )
    if parent.id is not None:
        record_audit_log(
            session,
            school_id=parent.school_id,
            actor_user_id=current_user.id,
            action="parent.deleted",
            entity_type="parent",
            entity_id=parent.id,
            before_data={
                "name": parent.name,
                "phone": parent.phone,
                "is_active": parent.is_active,
            },
            request_id=extract_request_id(request),
        )
    session.delete(parent)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Cannot delete parent with linked students or user accounts.",
        )
    return {"Ok": True}


@router.patch("/{parent_id}", response_model=ParentBlueprint)
def update_parent(
    parent_id: int,
    parent: ParentUpdate,
    session: SessionDep,
    current_user: CurrentUser,
    request: Request,
):
    parent_db = session.exec(
        select(ParentBlueprint)
        .where(ParentBlueprint.id == parent_id)
        .with_for_update()
    ).first()
    if not parent_db or parent_db.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Parent not found")
    was_active = parent_db.is_active
    parent_data = parent.model_dump(exclude_unset=True, exclude_none=True)
    if parent_data.get("name") is not None:
        parent_data["name"] = require_non_empty_text(
            parent_data["name"], "Parent name"
        )
    if parent_data.get("phone") is not None:
        normalized_phone = normalize_phone_or_400(parent_data["phone"])
        duplicate = session.exec(
            select(ParentBlueprint).where(
                ParentBlueprint.phone == normalized_phone,
                ParentBlueprint.school_id == current_user.school_id,
                ParentBlueprint.id != parent_id,
            )
        ).first()
        if duplicate is not None:
            raise HTTPException(
                status_code=409,
                detail="Another parent with this phone already exists",
            )
        parent_data["phone"] = normalized_phone
    parent_db.sqlmodel_update(parent_data)
    session.add(parent_db)
    if parent_db.id is not None and parent_db.is_active != was_active:
        record_audit_log(
            session,
            school_id=parent_db.school_id,
            actor_user_id=current_user.id,
            action="parent.archived" if not parent_db.is_active else "parent.restored",
            entity_type="parent",
            entity_id=parent_db.id,
            before_data={"is_active": was_active},
            after_data={"is_active": parent_db.is_active},
            request_id=extract_request_id(request),
        )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Another parent with this phone already exists",
        )
    session.refresh(parent_db)
    return parent_db
