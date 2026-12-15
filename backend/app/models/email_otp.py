from datetime import datetime

from pydantic import ConfigDict
from sqlalchemy import Column, DateTime
from sqlmodel import Field, SQLModel


# postgre sql table for otp
class OTP(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True)
    otp_hash: str
    expires_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )
    is_used: bool = Field(default=False)
    attempts: int = Field(default=0)
    created_at: datetime = Field(
        sa_column=Column(DateTime(timezone=True), nullable=False)
    )


# when user sends the request
class OTPSendRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")

    email: str


# when user submits their otp verification request for verification
class OTPVerifyRequest(SQLModel):
    model_config = ConfigDict(extra="forbid")

    email: str
    otp_code: str
