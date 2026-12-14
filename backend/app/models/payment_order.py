from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import ConfigDict
from sqlalchemy import CheckConstraint, Column, DateTime, Index, UniqueConstraint, text
from sqlmodel import Field, SQLModel

PAYMENT_ORDER_TTL_MINUTES = 15


class PaymentOrder(SQLModel, table=True):
    """Server-side payment intent binding expected amount, currency, and single active checkout per fee."""

    __table_args__ = (
        CheckConstraint(
            "expected_amount > 0",
            name="ck_paymentorder_expected_amount_positive",
        ),
        UniqueConstraint(
            "gateway_provider",
            "gateway_order_id",
            name="uq_paymentorder_provider_order_id",
        ),
        Index(
            "uq_paymentorder_active_fee",
            "fee_id",
            unique=True,
            postgresql_where=text("status IN ('CREATED', 'PENDING')"),
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True, ondelete="RESTRICT")
    fee_id: int = Field(foreign_key="feeobligation.id", index=True, ondelete="RESTRICT")
    user_id: int = Field(foreign_key="user.id", index=True, ondelete="RESTRICT")
    expected_amount: int
    currency: str = Field(default="INR", max_length=8)
    gateway_provider: str = Field(default="razorpay", max_length=32)
    gateway_order_id: str | None = Field(default=None, max_length=128)
    status: str = Field(default="CREATED", max_length=32)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    expires_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
        + timedelta(minutes=PAYMENT_ORDER_TTL_MINUTES),
        sa_column=Column(DateTime(timezone=True), nullable=False, index=True),
    )


class PaymentOrderCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    fee_id: int
    amount: int | None = Field(default=None, gt=0)
    gateway_provider: Literal["razorpay"] = "razorpay"


class PaymentOrderVerifyCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    gateway_payment_id: str = Field(min_length=1, max_length=128)
    gateway_signature: str | None = Field(default=None, min_length=1, max_length=256)


class PaymentOrderResponse(SQLModel):
    id: int
    school_id: int
    fee_id: int
    user_id: int
    expected_amount: int
    currency: str
    gateway_provider: str
    gateway_order_id: str | None = None
    status: str
    created_at: datetime
    expires_at: datetime
