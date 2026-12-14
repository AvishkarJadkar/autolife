"""Reminders and in-app notifications."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, Integer, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, UserOwned, UUIDPrimaryKey


class Reminder(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    """A scheduled nudge. The scheduler fires rows whose next_fire_at has passed.

    Lifecycle: active → (fires) → active again if recurring, else `fired` → `completed`.
    `cancelled` reminders never fire. Snoozing moves next_fire_at without touching the series.
    """

    __tablename__ = "reminders"
    __table_args__ = (
        # The scheduler's hot path: due rows across all users.
        Index(
            "ix_reminders_due",
            "next_fire_at",
            postgresql_where="status = 'active' AND next_fire_at IS NOT NULL",
        ),
    )

    title: Mapped[str] = mapped_column(String(300), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(40))
    # First occurrence (series anchor), UTC.
    remind_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recurrence_rule: Mapped[str | None] = mapped_column(String(200))
    # IANA zone the recurrence is evaluated in (captured from the profile at creation).
    timezone: Mapped[str] = mapped_column(String(64), nullable=False)
    # active | fired | completed | cancelled
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    # Next occurrence of the series (ignores snooze). Null when the series is exhausted.
    series_next_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the scheduler should fire next (series or snooze). Null = nothing scheduled.
    next_fire_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_fired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fire_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("calendar_events.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[str] = mapped_column(String(16), default="user", nullable=False)


class Notification(UUIDPrimaryKey, UserOwned, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_created", "user_id", "created_at"),
        # The worker's email queue: only rows still waiting are indexed.
        Index(
            "ix_notifications_email_pending",
            "created_at",
            postgresql_where=text("email_status = 'pending'"),
        ),
    )

    # reminder | event | system
    type: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    reminder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reminders.id", ondelete="SET NULL")
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Email copy: pending (new; the worker decides) | sent | skipped (not wanted, unverified
    # address, no SMTP or too old) | failed (gave up after retries).
    email_status: Mapped[str] = mapped_column(String(16), server_default="pending", nullable=False)
    email_attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0", nullable=False)
    email_last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    email_error: Mapped[str | None] = mapped_column(String(300))
