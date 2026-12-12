from datetime import datetime, timezone

from pydantic import ConfigDict
from sqlalchemy import CheckConstraint, Column, DateTime
from sqlmodel import Field, SQLModel


# Payment Model
class Payment(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payment_amount_positive"),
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


class PaymentCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    amount: int = Field(gt=0)
    date_time: str | None = None
    fee_id: int
    # The route uses the fee's student and sets server-authoritative status/timestamp.
    student_id: int
    status: str | None = None


class PaymentResponse(SQLModel):
    id: int
    amount: int
    date_time: str
    paid_at: datetime
    fee_id: int
    student_id: int
    school_id: int
    status: str
