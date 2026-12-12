import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Session


class SessionRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create(self, **fields) -> Session:
        session = Session(**fields)
        self.db.add(session)
        await self.db.flush()
        return session

    async def get_active_by_hash(self, token_hash: str, now: datetime) -> Session | None:
        stmt = select(Session).where(
            Session.token_hash == token_hash,
            Session.revoked_at.is_(None),
            Session.expires_at > now,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def list_active(self, user_id: uuid.UUID, now: datetime) -> list[Session]:
        stmt = (
            select(Session)
            .where(
                Session.user_id == user_id,
                Session.revoked_at.is_(None),
                Session.expires_at > now,
            )
            .order_by(Session.last_seen_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars())

    async def revoke(self, user_id: uuid.UUID, session_id: uuid.UUID, now: datetime) -> bool:
        stmt = (
            update(Session)
            .where(
                Session.id == session_id,
                Session.user_id == user_id,
                Session.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        result = await self.db.execute(stmt)
        return result.rowcount > 0

    async def revoke_all_except(
        self, user_id: uuid.UUID, keep_id: uuid.UUID | None, now: datetime
    ) -> int:
        stmt = update(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None))
        if keep_id is not None:
            stmt = stmt.where(Session.id != keep_id)
        result = await self.db.execute(stmt.values(revoked_at=now))
        return result.rowcount
