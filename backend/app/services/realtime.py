"""Fan-out of user events (e.g. new notifications) over Redis pub/sub → SSE."""

import json
import logging
import uuid
from typing import Any

from redis.exceptions import RedisError

from app.core.redis import get_redis

logger = logging.getLogger(__name__)


def channel(user_id: uuid.UUID) -> str:
    return f"user-events:{user_id}"


async def publish(user_id: uuid.UUID, event: str, payload: dict[str, Any]) -> None:
    """Best effort: clients also poll, so a failed publish delays but never loses data."""
    try:
        await get_redis().publish(
            channel(user_id), json.dumps({"event": event, "data": payload}, default=str)
        )
    except RedisError as exc:
        logger.error("realtime publish failed user_id=%s event=%s: %s", user_id, event, exc)
