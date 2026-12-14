"""Approval queue for assistant actions that need the user's explicit go-ahead.

Approving re-validates the stored arguments and runs the tool through the normal service
layer (actor="assistant"). The outcome is recorded on the approval, in the activity log
and as an event in the originating conversation, so the assistant learns what happened.
"""

import logging
import uuid

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.executor import validation_message
from app.ai.permissions import is_off, off_message
from app.ai.tools.base import ToolEnv
from app.ai.tools.catalog import REGISTRY
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.timeutil import utcnow
from app.models import ActionApproval
from app.services.context import UserContext, record
from app.services.conversations import ConversationService

logger = logging.getLogger(__name__)


class ApprovalService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def expire_stale(self) -> None:
        await self.db.execute(
            update(ActionApproval)
            .where(
                ActionApproval.user_id == self.ctx.user_id,
                ActionApproval.status == "pending",
                ActionApproval.expires_at < utcnow(),
            )
            .values(status="expired")
        )

    async def list(self, status: str | None, limit: int = 50) -> list[ActionApproval]:
        await self.expire_stale()
        stmt = select(ActionApproval).where(ActionApproval.user_id == self.ctx.user_id)
        if status:
            stmt = stmt.where(ActionApproval.status == status)
        stmt = stmt.order_by(ActionApproval.created_at.desc()).limit(limit)
        return list((await self.db.execute(stmt)).scalars())

    async def get(self, approval_id: uuid.UUID, *, lock: bool = False) -> ActionApproval:
        stmt = select(ActionApproval).where(
            ActionApproval.id == approval_id, ActionApproval.user_id == self.ctx.user_id
        )
        if lock:
            stmt = stmt.with_for_update()
        approval = (await self.db.execute(stmt)).scalar_one_or_none()
        if approval is None:
            raise NotFoundError("Approval not found")
        return approval

    async def _pending(self, approval_id: uuid.UUID) -> ActionApproval:
        approval = await self.get(approval_id, lock=True)
        if approval.status == "pending" and approval.expires_at < utcnow():
            approval.status = "expired"
        if approval.status != "pending":
            raise ConflictError(
                f"This action is already {approval.status}.", code="approval_not_pending"
            )
        return approval

    async def approve(self, approval_id: uuid.UUID) -> ActionApproval:
        approval = await self._pending(approval_id)
        approval.decided_at = utcnow()
        tool = REGISTRY.get(approval.tool_name)
        assistant_ctx = UserContext(self.ctx.user_id, self.ctx.timezone, actor="assistant")
        env = ToolEnv(self.db, assistant_ctx, approval.conversation_id)
        summary: str
        try:
            if tool is None:
                raise AppError("This action is no longer supported.", code="unknown_tool")
            if await is_off(self.db, self.ctx.user_id, tool.name):
                raise AppError(off_message(tool), code="tool_disabled")
            args = tool.args.model_validate(approval.payload)
            async with self.db.begin_nested():
                outcome = await tool.run(env, args)
        except ValidationError as exc:
            approval.status = "failed"
            approval.error = f"Invalid arguments: {validation_message(exc)}"
            summary = approval.error
        except AppError as exc:
            approval.status = "failed"
            approval.error = exc.message
            summary = exc.message
        except Exception as exc:
            logger.exception("approved action %s crashed", approval.tool_name)
            approval.status = "failed"
            approval.error = "The action failed because of an internal error."
            summary = f"{approval.error} ({type(exc).__name__})"
        else:
            approval.status = "executed"
            approval.result = {"summary": outcome.summary, "link": outcome.link, **outcome.data}
            summary = outcome.summary
        await record(
            self.db,
            self.ctx,
            f"approval.{approval.status}",
            entity_type="approval",
            entity_id=approval.id,
            data={"tool": approval.tool_name, "title": approval.title},
        )
        if approval.status == "executed":
            text = f"The user approved “{approval.title}”. It was carried out: {summary}."
        else:
            text = f"The user approved “{approval.title}”, but it failed: {summary}"
        await self._note(approval, text)
        return approval

    async def reject(self, approval_id: uuid.UUID) -> ActionApproval:
        approval = await self._pending(approval_id)
        approval.status = "rejected"
        approval.decided_at = utcnow()
        await record(
            self.db,
            self.ctx,
            "approval.rejected",
            entity_type="approval",
            entity_id=approval.id,
            data={"tool": approval.tool_name, "title": approval.title},
        )
        await self._note(approval, f"The user declined “{approval.title}”. Nothing was changed.")
        return approval

    async def _note(self, approval: ActionApproval, text: str) -> None:
        if approval.automation_run_id is not None:
            # The run that proposed this waits for decisions; resume it once none is pending.
            from app.automation.engine import approval_decided

            await self.db.flush()
            await approval_decided(self.db, approval.automation_run_id)
        if approval.conversation_id is None:
            return
        convs = ConversationService(self.db, self.ctx)
        try:
            conv = await convs.get(approval.conversation_id, lock=True)
        except NotFoundError:
            return
        await convs.append(conv, "event", text=text)
