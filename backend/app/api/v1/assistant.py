import json
import uuid
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response
from fastapi.responses import StreamingResponse

from app.ai.briefing import daily_briefing
from app.ai.orchestrator import run_turn
from app.ai.types import ProviderError
from app.api.deps import DB, Auth, Ctx
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit
from app.schemas.assistant import (
    ApprovalOut,
    AssistantStatus,
    BriefingOut,
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationRename,
    MessageCreate,
    MessageOut,
    ToolExecutionOut,
)
from app.services.ai_settings import status_for
from app.services.approvals import ApprovalService
from app.services.conversations import ConversationService

router = APIRouter(tags=["assistant"])


class AIUnavailable(AppError):
    status_code = 503
    code = "ai_not_configured"


def _provider_error(exc: ProviderError) -> AppError:
    err = AIUnavailable(exc.message) if exc.code == "ai_not_configured" else AppError(exc.message)
    err.code = exc.code
    if exc.code != "ai_not_configured":
        err.status_code = 502
    return err


@router.get("/assistant/status", response_model=AssistantStatus)
async def status(db: DB, ctx: Ctx) -> AssistantStatus:
    s = await status_for(db, ctx.user_id)
    return AssistantStatus(
        configured=s.configured, provider=s.provider, model=s.model, message=s.message
    )


@router.get("/assistant/briefing", response_model=BriefingOut)
async def briefing(db: DB, ctx: Ctx, auth: Auth, refresh: bool = False) -> BriefingOut:
    if refresh:
        await enforce_rate_limit(f"briefing:{ctx.user_id}", 10, 3600)
    try:
        return await daily_briefing(db, ctx, auth.user.profile.display_name, refresh=refresh)
    except ProviderError as exc:
        raise _provider_error(exc) from exc


@router.get("/assistant/conversations", response_model=list[ConversationOut])
async def list_conversations(
    db: DB, ctx: Ctx, q: Annotated[str | None, Query(max_length=200)] = None
) -> list[ConversationOut]:
    return [ConversationOut.model_validate(c) for c in await ConversationService(db, ctx).search(q)]


@router.post("/assistant/conversations", response_model=ConversationOut, status_code=201)
async def create_conversation(db: DB, ctx: Ctx, body: ConversationCreate) -> ConversationOut:
    return ConversationOut.model_validate(await ConversationService(db, ctx).create(body.title))


@router.get("/assistant/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(db: DB, ctx: Ctx, conversation_id: uuid.UUID) -> ConversationDetail:
    svc = ConversationService(db, ctx)
    conv = await svc.get(conversation_id)
    await ApprovalService(db, ctx).expire_stale()
    executions = []
    for e in await svc.executions(conversation_id):
        out = ToolExecutionOut.model_validate(e)
        out.link = (e.result or {}).get("link")
        executions.append(out)
    return ConversationDetail(
        conversation=ConversationOut.model_validate(conv),
        messages=[
            MessageOut.model_validate(m)
            for m in await svc.messages(conversation_id)
            if m.role != "tool"
        ],
        tool_executions=executions,
        approvals=[ApprovalOut.model_validate(a) for a in await svc.approvals(conversation_id)],
    )


@router.patch("/assistant/conversations/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    db: DB, ctx: Ctx, conversation_id: uuid.UUID, body: ConversationRename
) -> ConversationOut:
    return ConversationOut.model_validate(
        await ConversationService(db, ctx).rename(conversation_id, body.title)
    )


@router.delete("/assistant/conversations/{conversation_id}", status_code=204)
async def delete_conversation(db: DB, ctx: Ctx, conversation_id: uuid.UUID) -> Response:
    await ConversationService(db, ctx).delete(conversation_id)
    return Response(status_code=204)


@router.post(
    "/assistant/conversations/{conversation_id}/messages",
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def send_message(
    db: DB, ctx: Ctx, conversation_id: uuid.UUID, body: MessageCreate
) -> StreamingResponse:
    """Streams server-sent events: user_message, assistant_start, text, reset,
    assistant_message, tool_start, tool, error, done."""
    await ConversationService(db, ctx).get(conversation_id)  # 404 before streaming
    await enforce_rate_limit(f"assistant:{ctx.user_id}", 30, 60)
    user_id = ctx.user_id

    async def stream() -> AsyncIterator[str]:
        async for event in run_turn(user_id, conversation_id, body.content):
            payload = json.dumps(event["data"], default=str, ensure_ascii=False)
            yield f"event: {event['event']}\ndata: {payload}\n\n"

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/approvals", response_model=list[ApprovalOut])
async def list_approvals(
    db: DB,
    ctx: Ctx,
    status: Literal["pending", "executed", "failed", "rejected", "expired"] | None = None,
) -> list[ApprovalOut]:
    return [ApprovalOut.model_validate(a) for a in await ApprovalService(db, ctx).list(status)]


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalOut)
async def approve(db: DB, ctx: Ctx, approval_id: uuid.UUID) -> ApprovalOut:
    return ApprovalOut.model_validate(await ApprovalService(db, ctx).approve(approval_id))


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalOut)
async def reject(db: DB, ctx: Ctx, approval_id: uuid.UUID) -> ApprovalOut:
    return ApprovalOut.model_validate(await ApprovalService(db, ctx).reject(approval_id))
