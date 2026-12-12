"""Personal memory: what the user wants the assistant to remember.

* Explicit ("remember that…") → saved as active.
* Inferred by the assistant → saved as *proposed*; it is never used until the user
  confirms it on the Memory page.
* Deletion is a hard delete: forgetting means forgetting.
* Retrieval is per request and selective (full-text relevance + a few standing
  preferences), never "load everything into every prompt".
"""

import re
import uuid

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.core.timeutil import utcnow
from app.models import Memory
from app.schemas.memory import MemoryCreate, MemoryUpdate
from app.services.context import UserContext, record

MAX_MEMORIES = 2000
_WORD = re.compile(r"[\w']{3,}", re.UNICODE)
_STOP = {
    "the", "and", "for", "that", "this", "with", "you", "your", "are", "was", "what",
    "when", "where", "who", "how", "can", "could", "would", "should", "about", "from",
    "have", "has", "had", "will", "please", "tell", "me", "my", "our", "his", "her",
    "their", "them", "they", "remind", "remember", "today", "tomorrow", "make", "need",
}  # fmt: skip


def _or_query(text: str) -> str | None:
    words = []
    for w in _WORD.findall(text.lower()):
        w = w.replace("'", "")
        if len(w) >= 3 and w not in _STOP and w not in words:
            words.append(w)
    if not words:
        return None
    return " | ".join(f"{w}:*" for w in words[:20])


def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class MemoryService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    def _scope(self):  # type: ignore[no-untyped-def]
        return select(Memory).where(Memory.user_id == self.ctx.user_id)

    async def get(self, memory_id: uuid.UUID) -> Memory:
        mem = (
            await self.db.execute(self._scope().where(Memory.id == memory_id))
        ).scalar_one_or_none()
        if mem is None:
            raise NotFoundError("Memory not found")
        return mem

    async def search(
        self,
        q: str | None = None,
        status: str | None = None,
        kind: str | None = None,
        limit: int = 200,
    ) -> list[Memory]:
        stmt = self._scope()
        if status:
            stmt = stmt.where(Memory.status == status)
        if kind:
            stmt = stmt.where(Memory.kind == kind)
        if q and q.strip():
            term = q.strip()
            stmt = stmt.where(
                or_(
                    Memory.search_vector.op("@@")(func.websearch_to_tsquery("simple", term)),
                    Memory.content.ilike(_like(term), escape="\\"),
                )
            )
        stmt = stmt.order_by(Memory.status.desc(), Memory.updated_at.desc()).limit(limit)
        return list((await self.db.execute(stmt)).scalars())

    async def proposed_count(self) -> int:
        return (
            await self.db.execute(
                select(func.count()).where(
                    Memory.user_id == self.ctx.user_id, Memory.status == "proposed"
                )
            )
        ).scalar_one()

    async def relevant(self, text: str, limit: int = 8) -> list[Memory]:
        """Active memories relevant to `text`, plus the most recent standing preferences."""
        found: list[Memory] = []
        query = _or_query(text)
        if query:
            tsq = func.to_tsquery("simple", query)
            stmt = (
                self._scope()
                .where(Memory.status == "active", Memory.search_vector.op("@@")(tsq))
                .order_by(func.ts_rank(Memory.search_vector, tsq).desc())
                .limit(limit)
            )
            found = list((await self.db.execute(stmt)).scalars())
        prefs = (
            await self.db.execute(
                self._scope()
                .where(Memory.status == "active", Memory.kind == "preference")
                .order_by(Memory.updated_at.desc())
                .limit(5)
            )
        ).scalars()
        seen = {m.id for m in found}
        found.extend(m for m in prefs if m.id not in seen)
        return found

    async def mark_used(self, ids: list[uuid.UUID]) -> None:
        if ids:
            await self.db.execute(
                update(Memory)
                .where(Memory.user_id == self.ctx.user_id, Memory.id.in_(ids))
                .values(last_used_at=utcnow())
            )

    async def create(
        self,
        data: MemoryCreate,
        *,
        status: str = "active",
        conversation_id: uuid.UUID | None = None,
    ) -> tuple[Memory, bool]:
        """Returns (memory, created). An identical memory is reused, not duplicated."""
        existing = (
            await self.db.execute(
                self._scope().where(func.lower(Memory.content) == data.content.lower())
            )
        ).scalar_one_or_none()
        if existing is not None:
            if status == "active" and existing.status != "active":
                existing.status = "active"
                await self.db.flush()
                await self.db.refresh(existing)
            return existing, False
        total = (
            await self.db.execute(select(func.count()).where(Memory.user_id == self.ctx.user_id))
        ).scalar_one()
        if total >= MAX_MEMORIES:
            raise AppError(
                f"You have reached the limit of {MAX_MEMORIES} memories. Delete some first.",
                code="memory_limit",
            )
        mem = Memory(
            user_id=self.ctx.user_id,
            content=data.content,
            kind=data.kind,
            status=status,
            source="user" if self.ctx.actor == "user" else "assistant",
            conversation_id=conversation_id,
        )
        self.db.add(mem)
        await self.db.flush()
        await record(
            self.db,
            self.ctx,
            "memory.proposed" if status == "proposed" else "memory.created",
            entity_type="memory",
            entity_id=mem.id,
        )
        return mem, True

    async def update(self, memory_id: uuid.UUID, data: MemoryUpdate) -> Memory:
        mem = await self.get(memory_id)
        for key, value in data.model_dump(exclude_unset=True, exclude_none=True).items():
            setattr(mem, key, value)
        await self.db.flush()
        await self.db.refresh(mem)
        await record(self.db, self.ctx, "memory.updated", entity_type="memory", entity_id=mem.id)
        return mem

    async def confirm(self, memory_id: uuid.UUID) -> Memory:
        mem = await self.get(memory_id)
        mem.status = "active"
        await self.db.flush()
        await self.db.refresh(mem)
        await record(self.db, self.ctx, "memory.confirmed", entity_type="memory", entity_id=mem.id)
        return mem

    async def delete(self, memory_id: uuid.UUID) -> None:
        mem = await self.get(memory_id)
        await self.db.delete(mem)
        await self.db.flush()
        # The content itself is not logged: the user asked for it to be forgotten.
        await record(self.db, self.ctx, "memory.deleted", entity_type="memory", entity_id=mem.id)

    async def delete_all(self) -> int:
        result = await self.db.execute(delete(Memory).where(Memory.user_id == self.ctx.user_id))
        await record(self.db, self.ctx, "memory.cleared", data={"count": result.rowcount})
        return int(result.rowcount or 0)
