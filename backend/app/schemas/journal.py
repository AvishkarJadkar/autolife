import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, field_validator

from app.schemas.common import APIModel, clean_tags, clean_text

Mood = Annotated[int, Field(ge=1, le=5)]
Tags = Annotated[list[str] | None, AfterValidator(clean_tags)]


class _JournalFields(BaseModel):
    title: Annotated[str | None, Field(max_length=200)] = None
    content: Annotated[str | None, Field(max_length=100_000)] = None
    entry_date: date | None = None
    mood: Mood | None = None
    tags: Tags = None

    @field_validator("title")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return clean_text(v)


class JournalCreate(_JournalFields):
    pass


class JournalUpdate(_JournalFields):
    pass


class JournalOut(APIModel):
    id: uuid.UUID
    title: str | None
    content: str
    entry_date: date
    mood: int | None
    tags: list[str]
    created_at: datetime
    updated_at: datetime


class MoodPoint(BaseModel):
    date: date
    mood: float
    entries: int


class JournalStats(BaseModel):
    total_entries: int
    streak_days: int
    mood_by_day: list[MoodPoint]
