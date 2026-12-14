from datetime import datetime, timezone
from typing import Literal

from pydantic import ConfigDict
from sqlalchemy import CheckConstraint, Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel


# Payment Model
class Payment(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
        UniqueConstraint(
            "gateway_provider",
            "gateway_payment_id",
            name="uq_payment_gateway_provider_payment_id",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    amount: int
    date_time: str
    paid_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    fee_id: int = Field(foreign_key="feeobligation.id", ondelete="RESTRICT")
    student_id: int = Field(foreign_key="studentblueprint.id", ondelete="RESTRICT")
    school_id: int = Field(foreign_key="school.id", index=True, ondelete="RESTRICT")
    status: str
    payment_mode: str = Field(default="simulated", max_length=32)
    gateway_provider: str | None = Field(default=None, max_length=32)
    gateway_order_id: str | None = Field(default=None, max_length=128)
    gateway_payment_id: str | None = Field(default=None, max_length=128)
    recorded_by_user_id: int | None = Field(
        default=None, foreign_key="user.id", ondelete="RESTRICT"
    )


class PaymentCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(gt=0)
    date_time: str | None = None
    fee_id: int
    # The route uses the fee's student and sets server-authoritative status/timestamp.
    student_id: int
    status: str | None = None


class PaymentReverseCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["REVERSED", "REFUNDED"] = "REVERSED"
    reason: str = Field(min_length=3, max_length=500)


class PaymentResponse(SQLModel):
    id: int
    amount: int
    date_time: str
    paid_at: datetime
    fee_id: int
    student_id: int
    school_id: int
    status: str
    payment_mode: str
    gateway_provider: str | None = None
    gateway_order_id: str | None = None
    gateway_payment_id: str | None = None
    recorded_by_user_id: int | None = None
