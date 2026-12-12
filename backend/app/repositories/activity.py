import uuid
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ActivityLog


class ActivityRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def add(
        self,
        *,
        user_id: uuid.UUID | None,
        action: str,
        actor: str = "user",
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        data: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        self.db.add(
            ActivityLog(
                user_id=user_id,
                actor=actor,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                data=to_jsonable_python(data or {}),
                ip_address=ip_address,
            )
        )
        await self.db.flush()

    async def list_for_user(
        self, user_id: uuid.UUID, limit: int = 50, scope: str = "all"
    ) -> list[ActivityLog]:
        stmt = select(ActivityLog).where(ActivityLog.user_id == user_id)
        if scope == "security":
            stmt = stmt.where(ActivityLog.action.like("auth.%"))
        stmt = stmt.order_by(ActivityLog.created_at.desc()).limit(limit)
        return list((await self.db.execute(stmt)).scalars())
