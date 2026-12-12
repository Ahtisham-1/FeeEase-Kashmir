from datetime import datetime, timedelta, timezone

from sqlalchemy import Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel

IDEMPOTENCY_TTL_HOURS = 24


class PaymentIdempotency(SQLModel, table=True):
    """Stores processed payment idempotency keys scoped by school and user."""

    __table_args__ = (
        UniqueConstraint(
            "school_id",
            "user_id",
            "idempotency_key",
            name="uq_payment_idempotency_scope_key",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    idempotency_key: str = Field(max_length=128)
    fee_id: int = Field(foreign_key="feeobligation.id")
    amount: int
    request_hash: str = Field(max_length=64)
    payment_id: int = Field(foreign_key="payment.id")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    expires_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
        + timedelta(hours=IDEMPOTENCY_TTL_HOURS),
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )
