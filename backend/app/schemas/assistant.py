import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import APIModel


class AssistantStatus(BaseModel):
    configured: bool
    provider: str
    model: str | None
    message: str


class ApprovalOut(APIModel):
    id: uuid.UUID
    conversation_id: uuid.UUID | None
    automation_run_id: uuid.UUID | None = None
    tool_name: str
    risk: str
    title: str
    reason: str
    preview: dict[str, Any]
    status: str
    result: dict[str, Any] | None
    error: str | None
    created_at: datetime
    decided_at: datetime | None
    expires_at: datetime


class ToolExecutionOut(APIModel):
    id: uuid.UUID
    message_id: uuid.UUID | None
    tool_name: str
    risk: str
    status: str
    summary: str | None
    error: str | None
    approval_id: uuid.UUID | None
    link: str | None = None
    duration_ms: int | None
    created_at: datetime


class MessageOut(APIModel):
    id: uuid.UUID
    seq: int
    role: str  # user | assistant | event (tool messages are not shown)
    text: str
    status: str
    created_at: datetime


class ConversationOut(APIModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    last_message_at: datetime


class ConversationDetail(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut]
    tool_executions: list[ToolExecutionOut]
    approvals: list[ApprovalOut]


class ConversationCreate(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=120)] | None = None


class ConversationRename(BaseModel):
    title: Annotated[str, Field(min_length=1, max_length=120)]

    @field_validator("title")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be blank")
        return v


class MessageCreate(BaseModel):
    content: Annotated[str, Field(min_length=1, max_length=8000)]

    @field_validator("content")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Message cannot be empty")
        return v


class BriefingOut(BaseModel):
    text: str
    generated_at: datetime
    model: str | None
    cached: bool
