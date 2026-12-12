"""Who is acting, on whose data, in which timezone. Passed to every domain service.

The same services back both the REST API (actor="user") and, from Stage 3, AI tools
(actor="assistant"), so authorisation and validation are identical on both paths.
"""

import uuid
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.activity import ActivityRepository

Actor = Literal["user", "assistant", "system"]


@dataclass(frozen=True)
class UserContext:
    user_id: uuid.UUID
    timezone: str
    actor: Actor = "user"


async def record(
    db: AsyncSession,
    ctx: UserContext,
    action: str,
    *,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    data: dict[str, Any] | None = None,
) -> None:
    await ActivityRepository(db).add(
        user_id=ctx.user_id,
        actor=ctx.actor,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        data=data,
    )
