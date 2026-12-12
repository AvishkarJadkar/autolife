import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.schemas.common import APIModel, clean_text
from app.schemas.tasks import Rule

ReminderStatus = Literal["active", "fired", "completed", "cancelled"]
ReminderView = Literal["upcoming", "attention", "completed", "all"]


def _aware(v: datetime | None) -> datetime | None:
    if v is not None and v.tzinfo is None:
        raise ValueError("Datetime must include a timezone offset")
    return v


Aware = Annotated[datetime, AfterValidator(_aware)]


class _ReminderFields(BaseModel):
    notes: Annotated[str | None, Field(max_length=5000)] = None
    category: Annotated[str | None, Field(max_length=40)] = None
    recurrence_rule: Rule = None

    @field_validator("notes", "category")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return clean_text(v)


class ReminderCreate(_ReminderFields):
    title: Annotated[str, Field(min_length=1, max_length=300)]
    remind_at: Aware
    task_id: uuid.UUID | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be blank")
        return v


class ReminderUpdate(_ReminderFields):
    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    remind_at: Aware | None = None


class SnoozeRequest(BaseModel):
    minutes: Annotated[int, Field(ge=1, le=60 * 24 * 7)] | None = None
    until: Aware | None = None

    @model_validator(mode="after")
    def _one(self) -> "SnoozeRequest":
        if (self.minutes is None) == (self.until is None):
            raise ValueError("Provide either minutes or until")
        return self


class ReminderOut(APIModel):
    id: uuid.UUID
    title: str
    notes: str | None
    category: str | None
    remind_at: datetime
    recurrence_rule: str | None
    timezone: str
    status: ReminderStatus
    next_fire_at: datetime | None
    snoozed_until: datetime | None
    last_fired_at: datetime | None
    fire_count: int
    completed_at: datetime | None
    task_id: uuid.UUID | None
    event_id: uuid.UUID | None
    created_by: str
    created_at: datetime


class NotificationOut(APIModel):
    id: uuid.UUID
    type: str
    title: str
    body: str | None
    link: str | None
    data: dict[str, Any]
    reminder_id: uuid.UUID | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread_count: int
