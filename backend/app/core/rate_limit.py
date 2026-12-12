"""Fixed-window rate limiting backed by Redis."""

import logging
import time

from fastapi import Request
from redis.exceptions import RedisError

from app.core.errors import RateLimitedError
from app.core.redis import get_redis

logger = logging.getLogger(__name__)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


async def enforce_rate_limit(key: str, limit: int, window_seconds: int = 60) -> None:
    """Raise RateLimitedError when `key` exceeds `limit` hits in the current window.

    If Redis is unreachable the request is allowed (fail-open) and the failure is logged:
    an outage of the limiter must not lock every user out of the product.
    """
    bucket = int(time.time() // window_seconds)
    redis_key = f"ratelimit:{key}:{bucket}"
    try:
        redis = get_redis()
        count = await redis.incr(redis_key)
        if count == 1:
            await redis.expire(redis_key, window_seconds)
    except RedisError as exc:
        logger.error("rate limiter unavailable, allowing request: %s", exc)
        return
    if count > limit:
        raise RateLimitedError(
            "Too many attempts. Please wait a minute and try again.",
            details={"retry_after_seconds": window_seconds - int(time.time() % window_seconds)},
        )
