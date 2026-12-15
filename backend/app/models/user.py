from pydantic import ConfigDict
from sqlalchemy import Index, text
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    __table_args__ = (
        Index(
            "uq_user_parent_id_not_null",
            "parent_id",
            unique=True,
            postgresql_where=text("parent_id IS NOT NULL"),
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True, index=True)
    hashed_password: str
    role: str = Field(default="parent")
    parent_id: int | None = Field(
        default=None, foreign_key="parentblueprint.id", ondelete="RESTRICT"
    )
    school_id: int | None = Field(
        default=None, foreign_key="school.id", ondelete="RESTRICT"
    )


# Public signup accepts only email and password; backend forces role="parent".
class UserRegister(SQLModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str


# Admin-only creation input; backend derives school_id from the logged-in admin.
class AdminCreate(SQLModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    password: str


class UserResponse(SQLModel):
    id: int
    email: str
    role: str
    parent_id: int | None = None
    school_id: int | None = None


class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"
