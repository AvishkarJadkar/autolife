"""Whether a background worker is alive.

Automations, reminder delivery and calendar sync all run in the worker (`python -m app.worker`),
not in the API. The worker writes a short-lived heartbeat to Redis every couple of seconds; the
API reads it so the app can say plainly when the worker is down, instead of leaving runs queued
with no explanation.
"""

from datetime import UTC, datetime

from app.core.redis import get_redis
from app.core.timeutil import utcnow

HEARTBEAT_KEY = "autolife:worker:heartbeat"
# The worker beats every ~2 s; a missing beat for this long means no worker is running.
HEARTBEAT_TTL_SECONDS = 20


async def beat() -> None:
    await get_redis().set(HEARTBEAT_KEY, utcnow().isoformat(), ex=HEARTBEAT_TTL_SECONDS)


async def last_seen() -> datetime | None:
    """When a worker last checked in, or None if none has within the TTL."""
    raw = await get_redis().get(HEARTBEAT_KEY)
    if raw is None:
        return None
    seen = datetime.fromisoformat(raw)
    return seen if seen.tzinfo else seen.replace(tzinfo=UTC)
