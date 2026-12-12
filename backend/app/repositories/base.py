"""Ownership-enforcing helpers shared by repositories."""

import uuid
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError


def owned[T](model: type[T], user_id: uuid.UUID, *, include_deleted: bool = False) -> Select[Any]:
    """SELECT scoped to a user's own rows (and not soft-deleted, unless asked)."""
    stmt = select(model).where(model.user_id == user_id)  # type: ignore[attr-defined]
    if not include_deleted and hasattr(model, "deleted_at"):
        stmt = stmt.where(model.deleted_at.is_(None))  # type: ignore[attr-defined]
    return stmt


async def get_owned_or_404[T](
    db: AsyncSession, model: type[T], obj_id: uuid.UUID, user_id: uuid.UUID, label: str
) -> T:
    stmt = owned(model, user_id).where(model.id == obj_id)  # type: ignore[attr-defined]
    obj = (await db.execute(stmt)).unique().scalar_one_or_none()
    if obj is None:
        raise NotFoundError(f"{label} not found")
    return obj
