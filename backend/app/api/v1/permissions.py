"""Permissions: what the assistant and automations may do, and the activity log."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import DB, Ctx
from app.schemas.permissions import (
    ActivityCategory,
    ActivityPage,
    PermissionChangeOut,
    PermissionsOut,
    ToolPermissionIn,
)
from app.services.permissions import PermissionService

router = APIRouter(tags=["permissions"])


@router.get("/permissions", response_model=PermissionsOut)
async def get_permissions(db: DB, ctx: Ctx) -> PermissionsOut:
    return await PermissionService(db, ctx).get()


@router.put("/permissions/tools/{name}", response_model=PermissionChangeOut)
async def set_tool_permission(
    name: str, body: ToolPermissionIn, db: DB, ctx: Ctx
) -> PermissionChangeOut:
    """Set how one assistant action may be used. Turning it off withdraws its pending
    approvals; read-only actions can't be set to ask, consequential ones never to auto."""
    return await PermissionService(db, ctx).set_mode(name, body.mode)


@router.post("/permissions/reset", response_model=PermissionsOut)
async def reset_permissions(db: DB, ctx: Ctx) -> PermissionsOut:
    return await PermissionService(db, ctx).reset()


@router.get("/activity", response_model=ActivityPage)
async def activity(
    db: DB,
    ctx: Ctx,
    category: ActivityCategory | None = None,
    actor: Literal["user", "assistant", "system"] | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ActivityPage:
    return await PermissionService(db, ctx).activity(
        category=category, actor=actor, cursor=cursor, limit=limit
    )
