"""Goals, milestones, habits and habit logs."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDelete, Timestamps, UserOwned, UUIDPrimaryKey


class Goal(UUIDPrimaryKey, UserOwned, Timestamps, SoftDelete, Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("manual_progress BETWEEN 0 AND 100", name="manual_progress_range"),
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(40))
    target_date: Mapped[date | None] = mapped_column(Date)
    # active | completed | archived
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Used only when the goal has no milestones or linked tasks.
    manual_progress: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)

    milestones: Mapped[list["Milestone"]] = relationship(
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="Milestone.position",
        lazy="selectin",
    )


class Milestone(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "milestones"

    goal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    position: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)

    goal: Mapped[Goal] = relationship(back_populates="milestones")


class Habit(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "habits"
    __table_args__ = (CheckConstraint("target_per_period BETWEEN 1 AND 7", name="target_range"),)

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # daily | weekly
    frequency: Mapped[str] = mapped_column(String(8), default="daily", nullable=False)
    # For weekly habits: times per week. Daily habits use 1.
    target_per_period: Mapped[int] = mapped_column(SmallInteger, default=1, nullable=False)
    color: Mapped[str] = mapped_column(String(16), default="slate", nullable=False)
    goal_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("goals.id", ondelete="SET NULL"), index=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HabitLog(UUIDPrimaryKey, UserOwned, Base):
    __tablename__ = "habit_logs"
    __table_args__ = (
        UniqueConstraint("habit_id", "log_date", name="uq_habit_logs_habit_date"),
        Index("ix_habit_logs_user_date", "user_id", "log_date"),
    )

    habit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("habits.id", ondelete="CASCADE"), nullable=False
    )
    log_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
