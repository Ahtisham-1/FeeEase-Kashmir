from typing import TYPE_CHECKING, Literal, Optional

from pydantic import ConfigDict
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.student import StudentBlueprint


# Fee Obligation
class FeeObligation(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("fee_amount > 0", name="ck_feeobligation_fee_amount_positive"),
        UniqueConstraint(
            "student_id",
            "month",
            "academic_year",
            "fee_type",
            name="uq_fee_student_month_year_type",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    student_id: int = Field(foreign_key="studentblueprint.id", ondelete="RESTRICT")
    school_id: int = Field(foreign_key="school.id", index=True, ondelete="RESTRICT")
    fee_amount: int
    month: str
    academic_year: int
    fee_type: str
    fee_status: str = "pending"
    student: Optional["StudentBlueprint"] = Relationship(back_populates="feeobligation")


# Client fields for creating a fee; the server gets school_id from the student.
class FeeCreate(SQLModel):
    model_config = ConfigDict(extra="forbid") # type: ignore
    
    student_id: int
    fee_amount: int = Field(gt=0)
    month: str
    academic_year: int
    fee_type: str
    fee_status: str = "pending"


class FeeUpdate(SQLModel):
    model_config = ConfigDict(extra="forbid") # type: ignore

    fee_amount: int | None = Field(default=None, gt=0)
    month: str | None = None
    academic_year: int | None = None
    fee_type: Literal["tuition", "tuition+transport"] | None = None
    fee_status: Literal["pending", "partially_paid", "paid", "cancelled"] | None = None


# Assign fees class
class AssignFeesPayload(SQLModel):
    model_config = ConfigDict(extra="forbid") # type: ignore

    target_class: str
    target_month: str
    assign_fees: int = Field(gt=0)
    academic_year: int


class FeeResponse(SQLModel):
    id: int
    student_id: int
    school_id: int
    fee_amount: int
    month: str
    academic_year: int
    fee_type: str
    fee_status: str
