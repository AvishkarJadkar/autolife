"""AI daily briefing for the home screen: one model call over today's real data."""

import json
import logging
from datetime import datetime

from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompts import BRIEFING_PROMPT
from app.ai.types import ChatMessage, ProviderError, TurnComplete
from app.core.redis import get_redis
from app.core.timeutil import local_today, utcnow, zone
from app.schemas.assistant import BriefingOut
from app.services.ai_settings import get_user_provider
from app.services.context import UserContext
from app.services.planning import task_brief
from app.services.today import build_today

logger = logging.getLogger(__name__)
CACHE_SECONDS = 3 * 3600


def _key(ctx: UserContext) -> str:
    return f"briefing:{ctx.user_id}:{local_today(ctx.timezone).isoformat()}"


async def daily_briefing(
    db: AsyncSession, ctx: UserContext, display_name: str, *, refresh: bool = False
) -> BriefingOut:
    redis = get_redis()
    if not refresh:
        try:
            cached = await redis.get(_key(ctx))
        except RedisError as exc:
            logger.error("briefing cache unavailable: %s", exc)
            cached = None
        if cached:
            data = json.loads(cached)
            return BriefingOut(
                text=data["text"],
                generated_at=datetime.fromisoformat(data["generated_at"]),
                model=data.get("model"),
                cached=True,
            )

    provider = await get_user_provider(db, ctx.user_id)
    o = await build_today(db, ctx)
    tz = zone(ctx.timezone)
    payload = {
        "name": display_name,
        "now": utcnow().astimezone(tz).strftime("%A %d %B %Y, %H:%M"),
        "events": [
            {
                "title": e.title,
                "start": e.start.astimezone(tz).strftime("%H:%M"),
                "end": e.end.astimezone(tz).strftime("%H:%M"),
                "all_day": e.all_day,
            }
            for e in o.events
        ],
        "tasks_due_today_or_overdue": [task_brief(t) for t in o.tasks[:15]],
        "open_task_counts": o.task_counts.model_dump(),
        "reminders_next_24h": [
            {"title": r.title, "at": r.next_fire_at.astimezone(tz).strftime("%a %H:%M")}
            for r in o.reminders
            if r.next_fire_at
        ],
        "reminders_needing_attention": o.reminders_needing_attention,
        "habits": [{"title": h.title, "done_today": h.done_today} for h in o.habits],
        "goals": [{"title": g.title, "progress": g.progress} for g in o.goals],
        "free_minutes_left_today": o.free_minutes,
    }
    final: TurnComplete | None = None
    async for item in provider.stream_chat(
        system=BRIEFING_PROMPT,
        messages=[ChatMessage(role="user", text=json.dumps(payload, ensure_ascii=False))],
        tools=[],
        max_tokens=4000,
    ):
        if isinstance(item, TurnComplete):
            final = item
    if final is None or final.stop_reason == "refusal" or not final.text.strip():
        raise ProviderError("The model did not return a briefing.", code="ai_empty")
    out = BriefingOut(
        text=final.text.strip(), generated_at=utcnow(), model=final.model, cached=False
    )
    try:
        await redis.set(
            _key(ctx),
            json.dumps(
                {"text": out.text, "generated_at": out.generated_at.isoformat(), "model": out.model}
            ),
            ex=CACHE_SECONDS,
        )
    except RedisError as exc:
        logger.error("could not cache briefing: %s", exc)
    return out
