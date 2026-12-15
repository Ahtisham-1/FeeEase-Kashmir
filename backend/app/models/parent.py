from typing import TYPE_CHECKING

from pydantic import ConfigDict
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.student import StudentBlueprint
 

# Parent Blueprint
class ParentBlueprint(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint("school_id", "phone", name="uq_parent_school_phone"),
    )

    id: int | None = Field(default=None, primary_key=True)
    name: str
    phone: str
    is_active: bool = Field(
        default=True, sa_column_kwargs={"server_default": "true"}
    )
    students: list["StudentBlueprint"] = Relationship(back_populates="parent")
    school_id: int = Field(foreign_key="school.id", ondelete="RESTRICT")

 
# For Parent Update
class ParentUpdate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    phone: str | None = None
    is_active: bool | None = None


class ParentCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    phone: str