from typing import Any, Generic, TypeVar

from sqlalchemy import func
from sqlmodel import Session, SQLModel, select

T = TypeVar("T")


def escape_ilike_literal(value: str) -> str:
    """Escape ``\\``, ``%`` and ``_`` so user search text matches literally in ILIKE."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class PaginatedResponse(SQLModel, Generic[T]):
    """Envelope returned by paginated list endpoints."""

    total: int
    page: int
    limit: int
    data: list[T]


def paginate_query(
    session: Session,
    statement: Any,
    page: int,
    limit: int,
) -> PaginatedResponse[Any]:
    """Return total record count and one sorted page for a SQLModel select."""
    count_statement = select(func.count()).select_from(
        statement.order_by(None).subquery()
    )
    total = int(session.exec(count_statement).one())
    offset = (page - 1) * limit
    items = list(session.exec(statement.offset(offset).limit(limit)).all())
    return PaginatedResponse(
        total=total,
        page=page,
        limit=limit,
        data=items,
    )
