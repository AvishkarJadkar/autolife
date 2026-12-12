"""Conversation storage: append-only message history in the provider-neutral shape."""

import uuid
from typing import Any

from sqlalchemy import exists, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.types import ChatMessage, ToolCall, ToolResult
from app.core.errors import NotFoundError
from app.core.timeutil import utcnow
from app.models import ActionApproval, Conversation, Message, ToolExecution
from app.services.context import UserContext, record

DEFAULT_TITLE = "New conversation"
INTERRUPTED = "Not executed: the previous request was interrupted before this action ran."


def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def to_chat(m: Message) -> ChatMessage:
    return ChatMessage(
        role=m.role,  # type: ignore[arg-type]
        text=m.text,
        context=m.context,
        tool_calls=[
            ToolCall(c["id"], c["name"], c.get("input"), c.get("raw_arguments"))
            for c in m.tool_calls
        ],
        tool_results=[
            ToolResult(r["tool_use_id"], r["content"], bool(r.get("is_error")))
            for r in m.tool_results
        ],
        provider_state=m.provider_state,
    )


def normalize_history(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Every tool call must be answered before the conversation continues.

    If a run was interrupted after the model asked for tools but before results were
    stored, answer those calls with an error. Deterministic, so replays stay identical.
    """
    out: list[ChatMessage] = []
    for i, m in enumerate(messages):
        out.append(m)
        if m.role == "assistant" and m.tool_calls:
            nxt = messages[i + 1] if i + 1 < len(messages) else None
            answered = (
                {r.tool_use_id for r in nxt.tool_results} if nxt and nxt.role == "tool" else set()
            )
            missing = [c for c in m.tool_calls if c.id not in answered]
            if missing and (nxt is None or nxt.role != "tool"):
                out.append(
                    ChatMessage(
                        role="tool",
                        tool_results=[ToolResult(c.id, INTERRUPTED, True) for c in missing],
                    )
                )
    return out


class ConversationService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def get(self, conversation_id: uuid.UUID, *, lock: bool = False) -> Conversation:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == self.ctx.user_id
        )
        if lock:
            stmt = stmt.with_for_update()
        conv = (await self.db.execute(stmt)).scalar_one_or_none()
        if conv is None:
            raise NotFoundError("Conversation not found")
        return conv

    async def search(self, q: str | None, limit: int = 50) -> list[Conversation]:
        stmt = select(Conversation).where(Conversation.user_id == self.ctx.user_id)
        if q and q.strip():
            term = q.strip()
            matching = (
                select(Message.id)
                .where(
                    Message.conversation_id == Conversation.id,
                    Message.role.in_(("user", "assistant")),
                    or_(
                        Message.search_vector.op("@@")(func.websearch_to_tsquery("simple", term)),
                        Message.text.ilike(_like(term), escape="\\"),
                    ),
                )
                .correlate(Conversation)
            )
            stmt = stmt.where(
                or_(Conversation.title.ilike(_like(term), escape="\\"), exists(matching))
            )
        stmt = stmt.order_by(Conversation.last_message_at.desc()).limit(limit)
        return list((await self.db.execute(stmt)).scalars())

    async def create(self, title: str | None = None) -> Conversation:
        conv = Conversation(user_id=self.ctx.user_id, title=(title or DEFAULT_TITLE)[:120])
        self.db.add(conv)
        await self.db.flush()
        return conv

    async def rename(self, conversation_id: uuid.UUID, title: str) -> Conversation:
        conv = await self.get(conversation_id)
        conv.title = title[:120]
        await self.db.flush()
        return conv

    async def delete(self, conversation_id: uuid.UUID) -> None:
        conv = await self.get(conversation_id)
        # Pending approvals from a deleted conversation must not stay actionable.
        pending = (
            await self.db.execute(
                select(ActionApproval).where(
                    ActionApproval.conversation_id == conv.id, ActionApproval.status == "pending"
                )
            )
        ).scalars()
        for a in pending:
            a.status = "expired"
        await self.db.delete(conv)
        await self.db.flush()
        await record(
            self.db, self.ctx, "conversation.deleted", entity_type="conversation", entity_id=conv.id
        )

    async def messages(self, conversation_id: uuid.UUID) -> list[Message]:
        rows = await self.db.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id, Message.user_id == self.ctx.user_id)
            .order_by(Message.seq)
        )
        return list(rows.scalars())

    async def history(self, conversation_id: uuid.UUID) -> list[ChatMessage]:
        return normalize_history([to_chat(m) for m in await self.messages(conversation_id)])

    async def executions(self, conversation_id: uuid.UUID) -> list[ToolExecution]:
        rows = await self.db.execute(
            select(ToolExecution)
            .where(
                ToolExecution.conversation_id == conversation_id,
                ToolExecution.user_id == self.ctx.user_id,
            )
            .order_by(ToolExecution.created_at)
        )
        return list(rows.scalars())

    async def approvals(self, conversation_id: uuid.UUID) -> list[ActionApproval]:
        rows = await self.db.execute(
            select(ActionApproval).where(
                ActionApproval.conversation_id == conversation_id,
                ActionApproval.user_id == self.ctx.user_id,
            )
        )
        return list(rows.scalars())

    async def append(self, conv: Conversation, role: str, **fields: Any) -> Message:
        """Append a message. Callers hold the conversation row lock (get(..., lock=True))."""
        seq = (
            await self.db.execute(
                select(func.coalesce(func.max(Message.seq), 0)).where(
                    Message.conversation_id == conv.id
                )
            )
        ).scalar_one()
        msg = Message(
            user_id=self.ctx.user_id, conversation_id=conv.id, seq=seq + 1, role=role, **fields
        )
        self.db.add(msg)
        conv.last_message_at = utcnow()
        await self.db.flush()
        return msg


async def purge_expired_conversations(db: AsyncSession) -> int:
    """Delete conversations idle longer than each user's retention setting (0 = keep)."""
    result = await db.execute(
        text(
            """
            DELETE FROM conversations c
            USING user_preferences p
            WHERE p.user_id = c.user_id
              AND p.conversation_retention_days > 0
              AND c.last_message_at < now() - make_interval(days => p.conversation_retention_days)
            """
        )
    )
    return int(result.rowcount or 0)
