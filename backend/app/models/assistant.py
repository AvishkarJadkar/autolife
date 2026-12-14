"""AI assistant: conversations, messages, tool executions, approvals and personal memory."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, UserOwned, UUIDPrimaryKey

MEMORY_KINDS = (
    "person",
    "project",
    "preference",
    "goal",
    "date",
    "commitment",
    "fact",
)


class Conversation(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_last", "user_id", "last_message_at"),)

    title: Mapped[str] = mapped_column(String(120), default="New conversation", nullable=False)
    last_message_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Message(UUIDPrimaryKey, UserOwned, Base):
    """One persisted turn, in the provider-neutral shape of app.ai.types.ChatMessage."""

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_conversation_seq", "conversation_id", "seq", unique=True),
        Index("ix_messages_search", "search_vector", postgresql_using="gin"),
    )

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    # Position within the conversation; history is replayed in this order, never edited.
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    # user | assistant | tool | event
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # App-generated context sent with a user turn (time, relevant memories).
    context: Mapped[str | None] = mapped_column(Text)
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    tool_results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    # Raw provider content for exact replay (e.g. Claude thinking blocks). Never shown.
    provider_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(80))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    # ok | refused | truncated | error
    status: Mapped[str] = mapped_column(String(16), default="ok", nullable=False)
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple', coalesce(text, ''))", persisted=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ToolExecution(UUIDPrimaryKey, UserOwned, Base):
    """Every tool call the assistant made, whether it ran, failed or waits for approval."""

    __tablename__ = "tool_executions"
    __table_args__ = (Index("ix_tool_executions_conversation", "conversation_id", "created_at"),)

    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="CASCADE")
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("messages.id", ondelete="CASCADE")
    )
    tool_call_id: Mapped[str] = mapped_column(String(120), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    # read | reversible | consequential
    risk: Mapped[str] = mapped_column(String(16), nullable=False)
    input: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    # succeeded | failed | invalid | approval_required | denied
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(500))
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    approval_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("action_approvals.id", ondelete="SET NULL")
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ActionApproval(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    """An action the assistant proposed that only runs once the user approves it."""

    __tablename__ = "action_approvals"
    __table_args__ = (Index("ix_action_approvals_user_status", "user_id", "status"),)

    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL")
    )
    # Set when an automation run proposed this action; the run waits for the decision.
    automation_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("automation_runs.id", ondelete="SET NULL"), index=True
    )
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    risk: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    # Why approval is needed, shown on the card.
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    # Exactly what will run: validated tool arguments.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    # Human-readable preview: [{"label": str, "value": str}] or a plan structure.
    preview: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    # pending | executed | failed | rejected | expired
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Memory(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    """Something the user wants the assistant to remember. Hard-deleted on request."""

    __tablename__ = "memories"
    __table_args__ = (
        Index("ix_memories_user_status", "user_id", "status"),
        Index("ix_memories_search", "search_vector", postgresql_using="gin"),
    )

    content: Mapped[str] = mapped_column(String(1000), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="fact", nullable=False)
    # active: used by the assistant. proposed: suggested by the assistant, awaits the user.
    status: Mapped[str] = mapped_column(String(16), default="active", nullable=False)
    # user (typed it) | assistant (asked to remember / suggested)
    source: Mapped[str] = mapped_column(String(16), default="user", nullable=False)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL")
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple', content)", persisted=True)
    )
