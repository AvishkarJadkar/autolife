import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import APIModel, clean_text

GoalStatus = Literal["active", "completed", "archived"]
HabitColor = Literal["slate", "blue", "green", "amber", "rose", "violet"]


def _title(v: str | None) -> str | None:
    if v is None:
        return v
    v = v.strip()
    if not v:
        raise ValueError("Title cannot be blank")
    return v


class MilestoneCreate(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    due_date: date | None = None
    v_title = field_validator("title")(_title)


class MilestoneUpdate(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    due_date: date | None = None
    done: bool | None = None
    v_title = field_validator("title")(_title)


class MilestoneOut(APIModel):
    id: uuid.UUID
    title: str
    due_date: date | None
    completed_at: datetime | None
    position: int


class _GoalFields(BaseModel):
    description: Annotated[str | None, Field(max_length=10_000)] = None
    category: Annotated[str | None, Field(max_length=40)] = None
    target_date: date | None = None

    @field_validator("description", "category")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return clean_text(v)


class GoalCreate(_GoalFields):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    milestones: Annotated[list[MilestoneCreate], Field(max_length=50)] = []
    v_title = field_validator("title")(_title)


class GoalUpdate(_GoalFields):
    title: Annotated[str, Field(min_length=1, max_length=200)] | None = None
    status: GoalStatus | None = None
    manual_progress: Annotated[int, Field(ge=0, le=100)] | None = None
    v_title = field_validator("title")(_title)


class GoalOut(APIModel):
    id: uuid.UUID
    title: str
    description: str | None
    category: str | None
    target_date: date | None
    status: GoalStatus
    completed_at: datetime | None
    manual_progress: int
    milestones: list[MilestoneOut]
    created_at: datetime
    progress: int = 0
    progress_source: Literal["items", "manual"] = "manual"
    tasks_total: int = 0
    tasks_done: int = 0


class _HabitFields(BaseModel):
    description: Annotated[str | None, Field(max_length=2000)] = None
    color: HabitColor | None = None
    goal_id: uuid.UUID | None = None

    @field_validator("description")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return clean_text(v)


class HabitCreate(_HabitFields):
    title: Annotated[str, Field(min_length=1, max_length=120)]
    frequency: Literal["daily", "weekly"] = "daily"
    target_per_period: Annotated[int, Field(ge=1, le=7)] = 1
    v_title = field_validator("title")(_title)

    @model_validator(mode="after")
    def _target(self) -> "HabitCreate":
        if self.frequency == "daily":
            self.target_per_period = 1
        return self


class HabitUpdate(_HabitFields):
    title: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    frequency: Literal["daily", "weekly"] | None = None
    target_per_period: Annotated[int, Field(ge=1, le=7)] | None = None
    archived: bool | None = None
    v_title = field_validator("title")(_title)


class HabitOut(APIModel):
    id: uuid.UUID
    title: str
    description: str | None
    frequency: Literal["daily", "weekly"]
    target_per_period: int
    color: str
    goal_id: uuid.UUID | None
    archived_at: datetime | None
    created_at: datetime
    streak: int = 0
    best_streak: int = 0
    done_today: bool = False
    period_count: int = 0
    history: list[date] = []
