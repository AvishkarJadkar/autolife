import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.assistant import ApprovalOut
from app.schemas.common import APIModel

WorkflowKind = Literal["weekly_review", "daily_planning", "email_followup", "goal_planning"]
RunStatus = Literal["queued", "running", "waiting", "succeeded", "failed", "cancelled"]


class ScheduleIn(BaseModel):
    weekdays: Annotated[list[Annotated[int, Field(ge=0, le=6)]], Field(min_length=1, max_length=7)]
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="HH:MM, local time")

    @field_validator("weekdays")
    @classmethod
    def _unique(cls, v: list[int]) -> list[int]:
        return sorted(set(v))


class WorkflowUpdate(BaseModel):
    enabled: bool | None = None
    schedule: ScheduleIn | None = None


class RunInput(BaseModel):
    """What to run on. Goal planning needs the goal; other workflows take nothing."""

    goal_id: uuid.UUID | None = None


class AnswersIn(BaseModel):
    """Answers in the order of the run's questions (blank = no answer); skip=true skips them."""

    answers: Annotated[list[Annotated[str, Field(max_length=1000)]], Field(max_length=5)] = []
    skip: bool = False


class RunBrief(APIModel):
    id: uuid.UUID
    kind: str
    title: str
    trigger: str
    status: RunStatus
    waiting_for: Literal["approval", "input"] | None
    summary: str | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class WorkerStatusOut(BaseModel):
    """Whether a background worker is running. Runs only start while one is."""

    running: bool
    last_seen: datetime | None


class WorkflowOut(BaseModel):
    kind: WorkflowKind
    name: str
    description: str
    steps: list[str]
    needs: list[str]
    # False for workflows that run on demand only (e.g. goal planning, which needs a goal).
    schedulable: bool
    # The input a run needs (e.g. "goal_id"), or None.
    input_key: str | None
    enabled: bool
    schedule: ScheduleIn
    schedule_text: str
    next_run_at: datetime | None
    last_run: RunBrief | None
    # Why it can't run right now (e.g. Gmail not connected); None when it can.
    blocked_reason: str | None


class RunStepOut(APIModel):
    position: int
    key: str
    title: str
    status: Literal["pending", "running", "waiting", "succeeded", "failed", "skipped"]
    detail: str | None
    error: str | None
    attempts: int
    started_at: datetime | None
    finished_at: datetime | None


class RunOut(RunBrief):
    report: str | None
    questions: list[str]  # while waiting_for == "input"
    steps: list[RunStepOut]
    approvals: list[ApprovalOut]
