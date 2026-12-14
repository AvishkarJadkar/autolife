"""Runs one model-requested tool call: validate → policy → execute or request approval.

Every call is recorded in `tool_executions`, whatever the outcome. The text returned to
the model states plainly what happened, so it can never report an action that did not run.
"""

import json
import logging
import time
import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from pydantic import ValidationError

from app.ai.permissions import effective_mode, off_message
from app.ai.tools.base import ApprovalPreview, Tool, ToolEnv
from app.ai.tools.catalog import REGISTRY, policy_exempt
from app.ai.types import ToolCall
from app.core.errors import AppError
from app.core.timeutil import utcnow
from app.models import ActionApproval, ToolExecution

logger = logging.getLogger(__name__)

APPROVAL_TTL = timedelta(days=7)
ASK_REASON = "You asked to confirm changes the assistant makes (Settings → Preferences)."
CONSEQUENTIAL_REASON = "Deleting data or changing existing commitments always needs your approval."


@dataclass
class ExecResult:
    execution: ToolExecution
    approval: ActionApproval | None
    content: str  # what the model sees
    is_error: bool
    link: str | None = None


def _dump(data: Any) -> str:
    return json.dumps(data, default=str, ensure_ascii=False)


def validation_message(exc: ValidationError) -> str:
    parts = []
    for err in exc.errors()[:8]:
        loc = ".".join(str(p) for p in err["loc"]) or "arguments"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


async def approval_reason(
    env: ToolEnv, tool: Tool, args: Any, autonomy: str, overrides: dict[str, str] | None = None
) -> str | None:
    if tool.always_confirm:
        return tool.always_confirm
    if tool.risk == "consequential":
        return CONSEQUENTIAL_REASON
    if tool.escalate:
        reason = await tool.escalate(env, args)
        if reason:
            return reason
    if (
        tool.risk == "reversible"
        and effective_mode(tool, autonomy, overrides or {}) == "ask"
        and not policy_exempt(tool, args)
    ):
        return ASK_REASON
    return None


async def create_approval(
    env: ToolEnv, tool: Tool, args: Any, preview: ApprovalPreview, reason: str
) -> ActionApproval:
    """A pending approval for running `tool` with `args`. Nothing happens until it's approved."""
    approval = ActionApproval(
        id=uuid.uuid4(),
        user_id=env.ctx.user_id,
        conversation_id=env.conversation_id,
        tool_name=tool.name,
        risk=tool.risk,
        title=preview.title[:300],
        reason=reason[:300],
        payload=args.model_dump(mode="json"),
        preview=preview.as_json(),
        status="pending",
        expires_at=utcnow() + APPROVAL_TTL,
    )
    env.db.add(approval)
    await env.db.flush()
    return approval


async def execute_tool_call(
    env: ToolEnv,
    call: ToolCall,
    *,
    autonomy: str,
    message_id: uuid.UUID | None,
    overrides: dict[str, str] | None = None,
) -> ExecResult:
    started = time.monotonic()
    tool = REGISTRY.get(call.name)
    execution = ToolExecution(
        id=uuid.uuid4(),
        created_at=utcnow(),
        user_id=env.ctx.user_id,
        conversation_id=env.conversation_id,
        message_id=message_id,
        tool_call_id=call.id[:120],
        tool_name=call.name[:64],
        risk=tool.risk if tool else "read",
        input=call.input if call.input is not None else {"_raw": (call.raw_arguments or "")[:2000]},
        status="failed",
    )
    env.db.add(execution)

    def finish(
        status: str,
        content: dict[str, Any],
        *,
        error: str | None = None,
        summary: str | None = None,
        is_error: bool = False,
        approval: ActionApproval | None = None,
        link: str | None = None,
    ) -> ExecResult:
        execution.status = status
        execution.error = error
        execution.summary = (summary or "")[:500] or None
        execution.result = content
        execution.duration_ms = int((time.monotonic() - started) * 1000)
        if approval is not None:
            execution.approval_id = approval.id
        if link:
            content = {**content, "link": link}
            execution.result = content
        return ExecResult(execution, approval, _dump(content), is_error, link)

    if tool is None:
        msg = f"Unknown tool {call.name!r}."
        return finish("invalid", {"error": msg}, error=msg, summary=msg, is_error=True)
    if call.input is None:
        msg = "The tool arguments were not a valid JSON object."
        return finish(
            "invalid", {"error": msg}, error=msg, summary="Invalid arguments", is_error=True
        )
    if effective_mode(tool, autonomy, overrides or {}) == "off":
        msg = off_message(tool)
        return finish(
            "failed", {"error": msg}, error=msg, summary="Turned off by you", is_error=True
        )
    try:
        args = tool.args.model_validate(call.input)
    except ValidationError as exc:
        msg = validation_message(exc)
        return finish(
            "invalid",
            {"error": f"Invalid arguments: {msg}"},
            error=msg,
            summary="Invalid arguments",
            is_error=True,
        )

    try:
        if tool.check:
            await tool.check(env, args)
        reason = await approval_reason(env, tool, args, autonomy, overrides)
        if reason:
            preview = await tool.preview(env, args)
    except AppError as exc:
        return finish(
            "failed", {"error": exc.message}, error=exc.message, summary=exc.message, is_error=True
        )

    if reason:
        approval = await create_approval(env, tool, args, preview, reason)
        return finish(
            "approval_required",
            {
                "status": "awaiting_user_approval",
                "approval_id": str(approval.id),
                "note": "NOT done yet. The user sees an approval card with these exact details "
                "and decides. Do not say it is done; say it is waiting for their approval.",
            },
            summary=f"Waiting for approval: {preview.title}",
            approval=approval,
        )

    try:
        async with env.db.begin_nested():
            outcome = await tool.run(env, args)
    except AppError as exc:
        return finish(
            "failed", {"error": exc.message}, error=exc.message, summary=exc.message, is_error=True
        )
    except Exception as exc:  # unexpected: log it, tell the model it failed
        logger.exception("tool %s crashed", tool.name)
        msg = "The action failed because of an internal error."
        return finish(
            "failed",
            {"error": msg},
            error=f"{type(exc).__name__}: {exc}",
            summary=msg,
            is_error=True,
        )
    return finish(
        "succeeded",
        {"status": "succeeded", **outcome.data},
        summary=outcome.summary,
        link=outcome.link,
    )
