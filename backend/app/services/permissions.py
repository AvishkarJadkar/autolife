"""The Permissions page: per-tool assistant permissions and the activity log."""

import base64
import logging
import uuid
from datetime import datetime

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.permissions import (
    GROUPS,
    allowed_modes,
    default_mode,
    effective_mode,
    info,
    load_overrides,
)
from app.ai.tools.base import Tool
from app.ai.tools.catalog import REGISTRY, TOOLS
from app.automation import engine
from app.core.errors import AppError, NotFoundError
from app.core.timeutil import utcnow
from app.models import ActionApproval, ActivityLog, AIToolPermission, UserPreferences
from app.schemas.permissions import (
    ActivityItem,
    ActivityPage,
    PermissionChangeOut,
    PermissionsOut,
    ToolPermissionOut,
)
from app.services.context import UserContext, record

logger = logging.getLogger(__name__)

# Activity action prefixes per filter category.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "tasks": ("task.",),
    "reminders": ("reminder.",),
    "calendar": ("event.", "calendar."),
    "journal": ("journal.",),
    "goals": ("goal.", "habit."),
    "memory": ("memory.",),
    "email": ("email.",),
    "approvals": ("approval.",),
    "automations": ("automation.",),
    "assistant": ("conversation.", "ai.", "permission."),
    "security": ("auth.", "integration.", "account."),
    "settings": ("profile.", "preferences.", "onboarding.", "permission."),
}


class PermissionService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def _autonomy(self) -> str:
        value = await self.db.scalar(
            select(UserPreferences.ai_autonomy).where(UserPreferences.user_id == self.ctx.user_id)
        )
        return value or "ask"

    async def _pending_counts(self) -> dict[str, int]:
        rows = await self.db.execute(
            select(ActionApproval.tool_name, func.count())
            .where(
                ActionApproval.user_id == self.ctx.user_id,
                ActionApproval.status == "pending",
                ActionApproval.expires_at > utcnow(),
            )
            .group_by(ActionApproval.tool_name)
        )
        return {name: n for name, n in rows.all()}

    def _out(
        self, tool: Tool, autonomy: str, overrides: dict[str, str], pending: dict[str, int]
    ) -> ToolPermissionOut:
        meta = info(tool)
        mode = effective_mode(tool, autonomy, overrides)
        default = default_mode(tool, autonomy)
        return ToolPermissionOut(
            name=tool.name,
            label=meta.label,
            description=meta.description,
            group=meta.group,
            risk=tool.risk,
            modes=allowed_modes(tool),
            mode=mode,
            default_mode=default,
            custom=mode != default,
            pending_approvals=pending.get(tool.name, 0),
        )

    async def get(self) -> PermissionsOut:
        autonomy = await self._autonomy()
        overrides = await load_overrides(self.db, self.ctx.user_id)
        pending = await self._pending_counts()
        order = {g: i for i, g in enumerate(GROUPS)}
        tools = sorted(TOOLS, key=lambda t: (order.get(info(t).group, 99), t.risk != "read"))
        return PermissionsOut(
            autonomy=autonomy,  # type: ignore[arg-type]
            groups=GROUPS,
            tools=[self._out(t, autonomy, overrides, pending) for t in tools],
        )

    async def set_mode(self, tool_name: str, mode: str) -> PermissionChangeOut:
        tool = REGISTRY.get(tool_name)
        if tool is None or tool not in TOOLS:
            raise NotFoundError("Unknown action")
        if mode not in allowed_modes(tool):
            msg = (
                "Actions that delete data, change commitments or leave the app always ask first."
                if mode == "auto"
                else "Reading your data needs no approval: choose Automatic or Off."
            )
            raise AppError(msg, code="mode_not_allowed")
        autonomy = await self._autonomy()
        before = effective_mode(tool, autonomy, await load_overrides(self.db, self.ctx.user_id))
        if mode == default_mode(tool, autonomy):
            await self.db.execute(
                delete(AIToolPermission).where(
                    AIToolPermission.user_id == self.ctx.user_id,
                    AIToolPermission.tool_name == tool_name,
                )
            )
        else:
            stmt = insert(AIToolPermission).values(
                user_id=self.ctx.user_id, tool_name=tool_name, mode=mode
            )
            await self.db.execute(
                stmt.on_conflict_do_update(
                    index_elements=["user_id", "tool_name"],
                    set_={"mode": mode, "updated_at": func.now()},
                )
            )
        withdrawn = await self._withdraw(tool) if mode == "off" else 0
        if before != mode:
            await record(
                self.db,
                self.ctx,
                "permission.changed",
                data={"tool": tool_name, "label": info(tool).label, "from": before, "to": mode},
            )
        logger.info("user %s set %s to %s", self.ctx.user_id, tool_name, mode)
        overrides = await load_overrides(self.db, self.ctx.user_id)
        return PermissionChangeOut(
            tool=self._out(tool, autonomy, overrides, await self._pending_counts()),
            withdrawn=withdrawn,
        )

    async def _withdraw(self, tool: Tool) -> int:
        """Turning a tool off revokes approvals already waiting for it."""
        pending = (
            (
                await self.db.execute(
                    select(ActionApproval).where(
                        ActionApproval.user_id == self.ctx.user_id,
                        ActionApproval.tool_name == tool.name,
                        ActionApproval.status == "pending",
                    )
                )
            )
            .scalars()
            .all()
        )
        runs: set[uuid.UUID] = set()
        for a in pending:
            a.status = "expired"
            a.decided_at = utcnow()
            a.error = f"Withdrawn: you turned off “{info(tool).label}”."
            if a.automation_run_id:
                runs.add(a.automation_run_id)
        await self.db.flush()
        for run_id in runs:  # an automation waiting on these continues with what's left
            await engine.approval_decided(self.db, run_id)
        return len(pending)

    async def reset(self) -> PermissionsOut:
        await self.db.execute(
            delete(AIToolPermission).where(AIToolPermission.user_id == self.ctx.user_id)
        )
        await record(self.db, self.ctx, "permission.reset")
        return await self.get()

    # ── activity log ──────────────────────────────────────────────────────────

    async def activity(
        self,
        *,
        category: str | None,
        actor: str | None,
        cursor: str | None,
        limit: int,
    ) -> ActivityPage:
        stmt = select(ActivityLog).where(ActivityLog.user_id == self.ctx.user_id)
        if category:
            stmt = stmt.where(
                or_(*(ActivityLog.action.startswith(p) for p in CATEGORIES[category]))
            )
        if actor:
            stmt = stmt.where(ActivityLog.actor == actor)
        if cursor:
            at, row_id = _decode(cursor)
            stmt = stmt.where(
                or_(
                    ActivityLog.created_at < at,
                    and_(ActivityLog.created_at == at, ActivityLog.id < row_id),
                )
            )
        stmt = stmt.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(limit + 1)
        rows = list((await self.db.execute(stmt)).scalars())
        more = len(rows) > limit
        rows = rows[:limit]
        return ActivityPage(
            items=[ActivityItem.model_validate(r) for r in rows],
            next_cursor=_encode(rows[-1].created_at, rows[-1].id) if more and rows else None,
        )


def _encode(at: datetime, row_id: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(f"{at.isoformat()}|{row_id}".encode()).decode()


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        at, row_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(at), uuid.UUID(row_id)
    except (ValueError, UnicodeDecodeError) as exc:
        raise AppError("Invalid cursor.", code="invalid_cursor") from exc
