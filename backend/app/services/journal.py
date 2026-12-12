"""Journal entries: CRUD, full-text search, mood statistics."""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.timeutil import local_today, utcnow
from app.models import JournalEntry
from app.repositories.base import get_owned_or_404, owned
from app.schemas.journal import JournalCreate, JournalStats, JournalUpdate, MoodPoint
from app.services.context import UserContext, record
from app.services.streaks import daily_streak


@dataclass(frozen=True)
class JournalQuery:
    q: str | None = None
    tag: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    limit: int = 50
    offset: int = 0


class JournalService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def get(self, entry_id: uuid.UUID) -> JournalEntry:
        return await get_owned_or_404(self.db, JournalEntry, entry_id, self.ctx.user_id, "Entry")

    async def search(self, query: JournalQuery) -> tuple[list[JournalEntry], int]:
        stmt = owned(JournalEntry, self.ctx.user_id)
        if query.q:
            term = query.q.strip()
            escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            stmt = stmt.where(
                or_(
                    JournalEntry.search_vector.op("@@")(func.websearch_to_tsquery("simple", term)),
                    JournalEntry.title.ilike(f"%{escaped}%", escape="\\"),
                    JournalEntry.content.ilike(f"%{escaped}%", escape="\\"),
                )
            )
        if query.tag:
            stmt = stmt.where(JournalEntry.tags.contains([query.tag.lower()]))
        if query.date_from:
            stmt = stmt.where(JournalEntry.entry_date >= query.date_from)
        if query.date_to:
            stmt = stmt.where(JournalEntry.entry_date <= query.date_to)
        total = (
            await self.db.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()
        stmt = stmt.order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
        rows = (await self.db.execute(stmt.limit(query.limit).offset(query.offset))).scalars().all()
        return list(rows), total

    async def tags(self) -> list[str]:
        base = owned(JournalEntry, self.ctx.user_id).subquery()
        rows = await self.db.execute(
            select(func.unnest(base.c.tags).label("tag")).distinct().order_by("tag")
        )
        return list(rows.scalars())

    async def create(self, data: JournalCreate) -> JournalEntry:
        today = local_today(self.ctx.timezone)
        entry_date = data.entry_date or today
        if entry_date > today:
            raise AppError("Journal entries can't be dated in the future", code="future_entry")
        content = (data.content or "").strip()
        if not content and not data.title:
            raise AppError("Write something first", code="empty_entry")
        entry = JournalEntry(
            user_id=self.ctx.user_id,
            title=data.title,
            content=content,
            entry_date=entry_date,
            mood=data.mood,
            tags=data.tags or [],
        )
        self.db.add(entry)
        await self.db.flush()
        await self.db.refresh(entry)
        await record(
            self.db, self.ctx, "journal.created", entity_type="journal_entry", entity_id=entry.id
        )
        return entry

    async def update(self, entry_id: uuid.UUID, data: JournalUpdate) -> JournalEntry:
        entry = await self.get(entry_id)
        changes = data.model_dump(exclude_unset=True)
        if "entry_date" in changes:
            if changes["entry_date"] is None:
                changes.pop("entry_date")
            elif changes["entry_date"] > local_today(self.ctx.timezone):
                raise AppError("Journal entries can't be dated in the future", code="future_entry")
        if "content" in changes:
            changes["content"] = (changes["content"] or "").strip()
        if "tags" in changes and changes["tags"] is None:
            changes["tags"] = []
        for key, value in changes.items():
            setattr(entry, key, value)
        if not entry.content and not entry.title:
            raise AppError("An entry needs a title or some text", code="empty_entry")
        await self.db.flush()
        await self.db.refresh(entry)
        return entry

    async def delete(self, entry_id: uuid.UUID) -> None:
        entry = await self.get(entry_id)
        entry.deleted_at = utcnow()
        await record(
            self.db, self.ctx, "journal.deleted", entity_type="journal_entry", entity_id=entry.id
        )

    async def stats(self, days: int) -> JournalStats:
        today = local_today(self.ctx.timezone)
        since = today - timedelta(days=days - 1)
        base = owned(JournalEntry, self.ctx.user_id)
        total = (
            await self.db.execute(select(func.count()).select_from(base.subquery()))
        ).scalar_one()
        dates = (
            (
                await self.db.execute(
                    select(JournalEntry.entry_date)
                    .where(
                        JournalEntry.user_id == self.ctx.user_id, JournalEntry.deleted_at.is_(None)
                    )
                    .where(JournalEntry.entry_date >= today - timedelta(days=400))
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        mood_rows = (
            await self.db.execute(
                select(
                    JournalEntry.entry_date,
                    func.avg(JournalEntry.mood),
                    func.count(),
                )
                .where(
                    JournalEntry.user_id == self.ctx.user_id,
                    JournalEntry.deleted_at.is_(None),
                    JournalEntry.entry_date >= since,
                    JournalEntry.mood.is_not(None),
                )
                .group_by(JournalEntry.entry_date)
                .order_by(JournalEntry.entry_date)
            )
        ).all()
        return JournalStats(
            total_entries=total,
            streak_days=daily_streak(set(dates), today),
            mood_by_day=[
                MoodPoint(date=d, mood=round(float(m), 2), entries=c) for d, m, c in mood_rows
            ],
        )
