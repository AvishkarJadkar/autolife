"""The assistant loop for one user message.

user message → [model turn → tool calls → results]* → final answer, streamed as events.

* History is append-only: every turn is persisted in order and replayed unchanged.
* Each round is committed before the next starts, so a crash loses at most one round.
* Tool calls go through the executor (validation, policy, approvals, audit).
* Failures are reported to the user as errors; nothing is ever reported as done unless
  the tool result says it succeeded.
"""

import asyncio
import logging
import uuid
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Any

from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.ai.executor import execute_tool_call
from app.ai.permissions import effective_mode, info, load_overrides
from app.ai.prompts import SYSTEM_PROMPT, context_block
from app.ai.tools.base import ToolEnv
from app.ai.tools.catalog import TOOLS, tool_specs
from app.ai.types import ProviderError, TextDelta, ToolResult, TurnComplete
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.redis import get_redis
from app.core.timeutil import utcnow
from app.db.session import session_scope
from app.models import User
from app.schemas.assistant import ApprovalOut, MessageOut, ToolExecutionOut
from app.services.ai_settings import get_user_provider
from app.services.context import UserContext
from app.services.conversations import DEFAULT_TITLE, ConversationService
from app.services.memory import MemoryService

logger = logging.getLogger(__name__)

Event = dict[str, Any]
LOCK_TTL_SECONDS = 300


def _ev(name: str, data: Any) -> Event:
    return {"event": name, "data": data}


def _title_from(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 60 else line[:57].rstrip() + "…"


async def _acquire(conversation_id: uuid.UUID) -> bool:
    try:
        return bool(
            await get_redis().set(
                f"assistant:lock:{conversation_id}", "1", nx=True, ex=LOCK_TTL_SECONDS
            )
        )
    except RedisError as exc:  # fail open: a lock outage must not disable the assistant
        logger.error("assistant lock unavailable: %s", exc)
        return True


async def _release(conversation_id: uuid.UUID) -> None:
    try:
        await get_redis().delete(f"assistant:lock:{conversation_id}")
    except RedisError as exc:
        logger.error("could not release assistant lock: %s", exc)


async def run_turn(
    user_id: uuid.UUID, conversation_id: uuid.UUID, text: str
) -> AsyncIterator[Event]:
    if not await _acquire(conversation_id):
        yield _ev(
            "error",
            {"code": "busy", "message": "The assistant is still answering in this conversation."},
        )
        return
    try:
        async for event in _run(user_id, conversation_id, text):
            yield event
    except (asyncio.CancelledError, GeneratorExit):
        # The client went away (closed tab, Stop button). Committed rounds stay saved;
        # an unanswered tool call is repaired by normalize_history on the next turn.
        logger.info("assistant turn stopped by client (conversation %s)", conversation_id)
        raise
    finally:
        await _release(conversation_id)


async def _run(user_id: uuid.UUID, conversation_id: uuid.UUID, text: str) -> AsyncIterator[Event]:
    settings = get_settings()
    async with session_scope(user_id=user_id) as db:
        try:
            provider = await get_user_provider(db, user_id)  # the user's own model or the server's
        except (ProviderError, AppError) as exc:
            yield _ev("error", {"code": exc.code, "message": exc.message})
            return
        user = (
            await db.execute(
                select(User)
                .where(User.id == user_id)
                .options(selectinload(User.profile), selectinload(User.preferences))
            )
        ).scalar_one()
        tz = user.profile.timezone
        ctx = UserContext(user_id, tz, actor="user")
        assistant_ctx = UserContext(user_id, tz, actor="assistant")
        autonomy = user.preferences.ai_autonomy
        overrides = await load_overrides(db, user_id)
        turned_off = sorted(
            info(t).label for t in TOOLS if effective_mode(t, autonomy, overrides) == "off"
        )
        convs = ConversationService(db, ctx)

        # ── persist the user's message with its context block ─────────────────
        conv = await convs.get(conversation_id, lock=True)
        mem_svc = MemoryService(db, ctx)
        memories = await mem_svc.relevant(text)
        await mem_svc.mark_used([m.id for m in memories])
        p = user.profile
        hours = f"{p.work_start:%H:%M}–{p.work_end:%H:%M}" if p.work_start and p.work_end else None
        context = context_block(
            now=utcnow(),
            timezone=tz,
            display_name=p.display_name,
            work_hours=hours,
            memories=memories,
            turned_off=turned_off,
        )
        user_msg = await convs.append(conv, "user", text=text, context=context)
        if conv.title == DEFAULT_TITLE:
            conv.title = _title_from(text)
        await db.commit()
        yield _ev("user_message", MessageOut.model_validate(user_msg).model_dump(mode="json"))

        env = ToolEnv(db, assistant_ctx, conversation_id)
        specs = tool_specs()
        retried = False
        rounds = 0
        while True:
            rounds += 1
            if rounds > settings.ai_max_tool_rounds:
                yield _ev(
                    "error",
                    {
                        "code": "too_many_steps",
                        "message": f"Stopped after {settings.ai_max_tool_rounds} steps. "
                        "Ask me to continue if needed.",
                    },
                )
                break
            history = await convs.history(conversation_id)
            yield _ev("assistant_start", {"round": rounds})
            final: TurnComplete | None = None
            try:
                async for item in provider.stream_chat(
                    system=SYSTEM_PROMPT, messages=history, tools=specs
                ):
                    if isinstance(item, TextDelta):
                        yield _ev("text", {"text": item.text})
                    else:
                        final = item
            except ProviderError as exc:
                if exc.retryable and not retried:
                    retried = True
                    rounds -= 1
                    yield _ev("reset", {"reason": exc.message})
                    continue
                yield _ev("error", {"code": exc.code, "message": exc.message})
                break
            if final is None:
                logger.error("provider stream ended without a final turn")
                yield _ev(
                    "error",
                    {"code": "ai_incomplete", "message": "The model's reply was cut off."},
                )
                break

            status = {"refusal": "refused", "max_tokens": "truncated"}.get(final.stop_reason, "ok")
            conv = await convs.get(conversation_id, lock=True)
            reply = await convs.append(
                conv,
                "assistant",
                text=final.text,
                tool_calls=[asdict(c) for c in final.tool_calls],
                provider_state=final.provider_state,
                model=final.model,
                input_tokens=final.input_tokens,
                output_tokens=final.output_tokens,
                status=status,
            )
            yield _ev("assistant_message", MessageOut.model_validate(reply).model_dump(mode="json"))

            if final.stop_reason == "refusal":
                await db.commit()
                yield _ev(
                    "error",
                    {
                        "code": "ai_refused",
                        "message": final.refusal_detail or "The model declined this request.",
                    },
                )
                break
            if not final.tool_calls:
                await db.commit()
                if final.stop_reason == "max_tokens":
                    yield _ev(
                        "error",
                        {"code": "ai_truncated", "message": "The reply hit the length limit."},
                    )
                break

            results: list[ToolResult] = []
            for call in final.tool_calls:
                yield _ev("tool_start", {"tool_call_id": call.id, "tool_name": call.name})
                if final.stop_reason == "max_tokens":
                    # A cut-off tool input may parse as a valid but incomplete object.
                    results.append(
                        ToolResult(call.id, "Not executed: your output was cut off.", True)
                    )
                    continue
                outcome = await execute_tool_call(
                    env, call, autonomy=autonomy, message_id=reply.id, overrides=overrides
                )
                results.append(ToolResult(call.id, outcome.content, outcome.is_error))
                execution = ToolExecutionOut.model_validate(outcome.execution)
                execution.link = outcome.link
                yield _ev(
                    "tool",
                    {
                        "execution": execution.model_dump(mode="json"),
                        "approval": ApprovalOut.model_validate(outcome.approval).model_dump(
                            mode="json"
                        )
                        if outcome.approval
                        else None,
                    },
                )
            conv = await convs.get(conversation_id, lock=True)
            await convs.append(conv, "tool", tool_results=[asdict(r) for r in results])
            await db.commit()

        yield _ev("done", {"conversation": {"id": str(conv.id), "title": conv.title}})
