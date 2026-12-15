from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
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
    email: str
    password: str


# Admin-only creation input; backend derives school_id from the logged-in admin.
class AdminCreate(SQLModel):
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
