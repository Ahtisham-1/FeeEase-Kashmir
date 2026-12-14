from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel


class WebhookEvent(SQLModel, table=True):
    """Deduplication log ensuring each gateway webhook event is processed at most once per school."""

    __table_args__ = (
        UniqueConstraint(
            "provider",
            "school_id",
            "event_id",
            name="uq_webhook_event_provider_school_event",
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    provider: str = Field(max_length=32)
    school_id: int = Field(foreign_key="school.id", index=True, ondelete="RESTRICT")
    event_id: str = Field(max_length=128)
    event_type: str = Field(max_length=64)
    status: str = Field(default="PROCESSED", max_length=32)
    received_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
