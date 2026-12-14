import uuid
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import APIModel, clean_text
from app.schemas.reminders import Aware
from app.schemas.tasks import Rule

EventColor = Literal["default", "blue", "green", "amber", "rose", "violet"]
MAX_EVENT_DURATION = timedelta(days=31)


class _EventFields(BaseModel):
    description: Annotated[str | None, Field(max_length=10_000)] = None
    location: Annotated[str | None, Field(max_length=300)] = None
    all_day: bool | None = None
    recurrence_rule: Rule = None
    color: EventColor | None = None
    remind_minutes_before: Annotated[int | None, Field(ge=0, le=10080)] = None
    task_id: uuid.UUID | None = None

    @field_validator("description", "location")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return clean_text(v)


class EventCreate(_EventFields):
    title: Annotated[str, Field(min_length=1, max_length=300)]
    start_at: Aware
    end_at: Aware
    # "google" also creates it in the user's Google Calendar (needs Calendar connected).
    calendar: Literal["local", "google"] = "local"

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be blank")
        return v

    @model_validator(mode="after")
    def _times(self) -> "EventCreate":
        validate_span(self.start_at, self.end_at)
        return self


class EventUpdate(_EventFields):
    title: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    start_at: Aware | None = None
    end_at: Aware | None = None


def validate_span(start: datetime, end: datetime) -> None:
    if end <= start:
        raise ValueError("End must be after start")
    if end - start > MAX_EVENT_DURATION:
        raise ValueError("Events can last at most 31 days")


class EventOut(APIModel):
    id: uuid.UUID
    title: str
    description: str | None
    location: str | None
    start_at: datetime
    end_at: datetime
    all_day: bool
    timezone: str
    recurrence_rule: str | None
    color: str
    remind_minutes_before: int | None
    source: str
    task_id: uuid.UUID | None
    created_by: str
    created_at: datetime


class Occurrence(BaseModel):
    event_id: uuid.UUID
    title: str
    location: str | None
    color: str
    all_day: bool
    is_recurring: bool
    start: datetime
    end: datetime


class EventSaveOut(BaseModel):
    event: EventOut
    conflicts: list[Occurrence]


class ConflictCheck(BaseModel):
    start_at: Aware
    end_at: Aware
    exclude_event_id: uuid.UUID | None = None


class ExcludeOccurrence(BaseModel):
    occurrence_start: Aware


class FreeSlot(BaseModel):
    start: datetime
    end: datetime
    minutes: int


class FreeSlotsOut(BaseModel):
    date: date
    window_start: datetime
    window_end: datetime
    slots: list[FreeSlot]
