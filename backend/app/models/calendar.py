"""Calendar events."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, SoftDelete, Timestamps, UserOwned, UUIDPrimaryKey


class CalendarEvent(UUIDPrimaryKey, UserOwned, Timestamps, SoftDelete, Base):
    __tablename__ = "calendar_events"
    __table_args__ = (
        Index("ix_calendar_events_user_start", "user_id", "start_at"),
        Index("ix_calendar_events_external", "user_id", "source", "external_id"),
    )

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(300))
    # First occurrence, UTC. For all-day events: local midnight of the start day.
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    all_day: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    recurrence_rule: Mapped[str | None] = mapped_column(String(200))
    # Last possible occurrence start (null = unbounded). Lets range queries skip dead series.
    recurrence_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Occurrence starts (UTC) removed from a recurring series.
    excluded_starts: Mapped[list[datetime]] = mapped_column(
        ARRAY(DateTime(timezone=True)), default=list, server_default="{}", nullable=False
    )
    color: Mapped[str] = mapped_column(String(16), default="default", nullable=False)
    remind_minutes_before: Mapped[int | None] = mapped_column(Integer)
    # local | google (a copy of a Google Calendar event, kept in sync both ways)
    source: Mapped[str] = mapped_column(String(16), default="local", nullable=False)
    external_id: Mapped[str | None] = mapped_column(String(255))
    external_etag: Mapped[str | None] = mapped_column(String(255))
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL")
    )
    created_by: Mapped[str] = mapped_column(String(16), default="user", nullable=False)
