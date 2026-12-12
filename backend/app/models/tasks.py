"""Tasks and subtasks."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    Time,
)
from sqlalchemy.dialects.postgresql import ARRAY, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDelete, Timestamps, UserOwned, UUIDPrimaryKey

PRIORITIES = ("low", "medium", "high", "critical")
PRIORITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1}
STATUSES = ("todo", "in_progress", "done", "cancelled")


class Task(UUIDPrimaryKey, UserOwned, Timestamps, SoftDelete, Base):
    __tablename__ = "tasks"
    __table_args__ = (
        Index("ix_tasks_user_status_due", "user_id", "status", "due_date"),
        Index("ix_tasks_tags", "tags", postgresql_using="gin"),
        Index("ix_tasks_search", "search_vector", postgresql_using="gin"),
    )

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="todo", nullable=False)
    priority: Mapped[str] = mapped_column(String(10), default="medium", nullable=False)
    # Due date/time are wall-clock values in the user's timezone ("due Friday 5pm").
    due_date: Mapped[date | None] = mapped_column(Date)
    due_time: Mapped[time | None] = mapped_column(Time)
    category: Mapped[str | None] = mapped_column(String(40))
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), default=list, server_default="{}", nullable=False
    )
    recurrence_rule: Mapped[str | None] = mapped_column(String(200))
    # First due date of the series; COUNT/UNTIL in the rule are evaluated from here.
    recurrence_anchor: Mapped[date | None] = mapped_column(Date)
    # All instances of a recurring task share a series id (the first instance's id).
    series_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), index=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # "user" | "assistant" — who created it, for transparency.
    created_by: Mapped[str] = mapped_column(String(16), default="user", nullable=False)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('simple', coalesce(title, '') || ' ' || coalesce(description, ''))",
            persisted=True,
        ),
    )

    subtasks: Mapped[list["Subtask"]] = relationship(
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="Subtask.position",
        lazy="selectin",
    )


class Subtask(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "subtasks"

    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    position: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)

    task: Mapped[Task] = relationship(back_populates="subtasks")
