from typing import Any

from fastapi import Request
from sqlmodel import Session

from app.models.audit_log import AuditLog


def extract_request_id(request: Request | None) -> str | None:
    if request is None:
        return None
    raw = (request.headers.get("x-request-id") or "").strip()
    return raw[:128] if raw else None


def record_audit_log(
    session: Session,
    *,
    school_id: int,
    actor_user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int,
    before_data: dict[str, Any] | None = None,
    after_data: dict[str, Any] | None = None,
    request_id: str | None = None,
) -> AuditLog:
    """Append an AuditLog entry inside the caller's open transaction (never commits independently)."""
    entry = AuditLog(
        school_id=school_id,
        actor_user_id=actor_user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before_json=before_data,
        after_json=after_data,
        request_id=request_id,
    )
    session.add(entry)
    return entry
