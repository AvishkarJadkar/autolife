import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import APIModel

MemoryKind = Literal["person", "project", "preference", "goal", "date", "commitment", "fact"]
MemoryStatus = Literal["active", "proposed"]


def _content(v: str | None) -> str | None:
    if v is None:
        return v
    v = " ".join(v.split())
    if not v:
        raise ValueError("Memory cannot be blank")
    return v


class MemoryCreate(BaseModel):
    content: Annotated[str, Field(min_length=1, max_length=1000)]
    kind: MemoryKind = "fact"
    v_content = field_validator("content")(_content)


class MemoryUpdate(BaseModel):
    content: Annotated[str, Field(min_length=1, max_length=1000)] | None = None
    kind: MemoryKind | None = None
    v_content = field_validator("content")(_content)


class MemoryOut(APIModel):
    id: uuid.UUID
    content: str
    kind: str
    status: str
    source: str
    conversation_id: uuid.UUID | None
    last_used_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MemoryList(BaseModel):
    items: list[MemoryOut]
    proposed_count: int
