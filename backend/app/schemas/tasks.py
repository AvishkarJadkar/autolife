import uuid
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.core.recurrence import RecurrenceError, normalize_rule
from app.schemas.common import APIModel, clean_tags, clean_text

Priority = Literal["low", "medium", "high", "critical"]
Status = Literal["todo", "in_progress", "done", "cancelled"]
View = Literal["today", "upcoming", "all", "completed", "overdue"]


def _rule(v: str | None) -> str | None:
    try:
        return normalize_rule(v)
    except RecurrenceError as exc:
        raise ValueError(str(exc)) from exc


Rule = Annotated[str | None, AfterValidator(_rule)]
Title = Annotated[str, Field(min_length=1, max_length=500)]
Tags = Annotated[list[str] | None, AfterValidator(clean_tags)]


class SubtaskCreate(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=300)]


class SubtaskUpdate(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    done: bool | None = None


class SubtaskOut(APIModel):
    id: uuid.UUID
    title: str
    completed_at: datetime | None
    position: int


class _TaskFields(BaseModel):
    description: Annotated[str | None, Field(max_length=20_000)] = None
    priority: Priority | None = None
    status: Status | None = None
    due_date: date | None = None
    due_time: time | None = None
    category: Annotated[str | None, Field(max_length=40)] = None
    tags: Tags = None
    recurrence_rule: Rule = None
    goal_id: uuid.UUID | None = None

    @field_validator("description", "category")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return clean_text(v)


class TaskCreate(_TaskFields):
    title: Title
    subtasks: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=300)]], Field(max_length=50)
    ] = []

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be blank")
        return v

    @model_validator(mode="after")
    def _consistency(self) -> "TaskCreate":
        if self.due_time and not self.due_date:
            raise ValueError("A due time needs a due date")
        if self.recurrence_rule and not self.due_date:
            raise ValueError("Recurring tasks need a due date")
        return self


class TaskUpdate(_TaskFields):
    title: Title | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, v: str | None) -> str | None:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be blank")
        return v


class TaskOut(APIModel):
    id: uuid.UUID
    title: str
    description: str | None
    status: Status
    priority: Priority
    due_date: date | None
    due_time: time | None
    category: str | None
    tags: list[str]
    recurrence_rule: str | None
    series_id: uuid.UUID | None
    goal_id: uuid.UUID | None
    completed_at: datetime | None
    created_by: str
    created_at: datetime
    updated_at: datetime
    subtasks: list[SubtaskOut]
    is_overdue: bool = False


class TaskCompleteOut(BaseModel):
    task: TaskOut
    next_task: TaskOut | None


class TaskCounts(BaseModel):
    today: int
    overdue: int
    upcoming: int
    all: int
    completed: int


class TaskFacets(BaseModel):
    tags: list[str]
    categories: list[str]
