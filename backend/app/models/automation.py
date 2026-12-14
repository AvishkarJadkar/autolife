"""Automations: built-in multi-step workflows, their runs and each run's steps.

A workflow is one of the built-in kinds (app/automation/workflows.py) that a user can run by hand
or on a schedule. A run executes the workflow's steps in order in the background worker; each
step's status is stored, so progress survives restarts and is visible in the UI. A step that
proposes changes creates ordinary action approvals (linked by automation_run_id) and the run waits
until the user has decided on all of them.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UserOwned, UUIDPrimaryKey


class AutomationWorkflow(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "automation_workflows"
    __table_args__ = (
        Index("uq_automation_workflows_user_kind", "user_id", "kind", unique=True),
        Index("ix_automation_workflows_due", "enabled", "next_run_at"),
    )

    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # weekly_review, ...
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # {"weekdays": [0..6], "time": "HH:MM"} in the user's timezone (Monday = 0).
    schedule: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AutomationRun(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "automation_runs"
    __table_args__ = (
        Index("ix_automation_runs_status_queued", "status", "queued_at"),
        Index("ix_automation_runs_user_created", "user_id", "created_at"),
    )

    workflow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("automation_workflows.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger: Mapped[str] = mapped_column(String(16), nullable=False)  # manual | schedule
    # queued -> running -> (waiting -> queued -> running)* -> succeeded | failed | cancelled
    status: Mapped[str] = mapped_column(String(16), default="queued", nullable=False)
    # While status is "waiting": "approval" (proposed actions) or "input" (questions for the user).
    waiting_for: Mapped[str | None] = mapped_column(String(16))
    current_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Outputs of finished steps, read by later steps; "input" holds the run's input (e.g. which
    # goal to plan) and "answers" the user's answers to a step's questions.
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(500))
    report: Mapped[str | None] = mapped_column(Text)  # Markdown
    error: Mapped[str | None] = mapped_column(Text)
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set while a worker executes it; a stale lock means the worker died mid-run.
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    steps: Mapped[list["AutomationRunStep"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="AutomationRunStep.position",
        lazy="raise",
    )


class AutomationRunStep(UUIDPrimaryKey, UserOwned, Base):
    __tablename__ = "automation_run_steps"
    __table_args__ = (Index("uq_automation_run_steps_pos", "run_id", "position", unique=True),)

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("automation_runs.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    key: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    # pending | running | waiting | succeeded | failed | skipped
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    detail: Mapped[str | None] = mapped_column(String(500))  # one line for the UI
    error: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    run: Mapped[AutomationRun] = relationship(back_populates="steps")
