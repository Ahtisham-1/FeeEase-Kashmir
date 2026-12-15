from typing import TYPE_CHECKING, Optional

from pydantic import ConfigDict
from sqlalchemy import CheckConstraint
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.fee import FeeObligation
    from app.models.parent import ParentBlueprint


# Student blueprint
class StudentBlueprint(SQLModel, table=True):
    __table_args__ = (
        CheckConstraint("tuition_fee > 0", name="ck_student_tuition_fee_positive"),
        CheckConstraint(
            "transport_fee >= 0", name="ck_student_transport_fee_non_negative"
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    parent_id: int | None = Field(
        default=None, foreign_key="parentblueprint.id", ondelete="RESTRICT"
    )
    student_name: str
    phone: str
    grade: str
    tuition_fee: int
    has_transport: bool = False
    transport_fee: int = 0
    is_active: bool = Field(
        default=True, sa_column_kwargs={"server_default": "true"}
    )
    parent: Optional["ParentBlueprint"] = Relationship(back_populates="students")
    feeobligation: list["FeeObligation"] = Relationship(back_populates="student")
    school_id: int = Field(foreign_key="school.id", ondelete="RESTRICT")


# For student update
class StudentUpdate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    student_name: str | None = None
    parent_id: int | None = None
    phone: str | None = None
    grade: str | None = None
    tuition_fee: int | None = Field(default=None, gt=0)
    has_transport: bool | None = None
    transport_fee: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class StudentCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    parent_id: int | None = None
    student_name: str
    phone: str
    grade: str
    tuition_fee: int = Field(gt=0)
    has_transport: bool = False
    transport_fee: int = Field(default=0, ge=0)
