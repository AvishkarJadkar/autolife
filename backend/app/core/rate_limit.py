"""Fixed-window rate limiting backed by Redis."""

import ipaddress
import logging
import time
from functools import lru_cache

from fastapi import Request
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.errors import RateLimitedError
from app.core.redis import get_redis

logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _networks(raw: str) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    return tuple(ipaddress.ip_network(p.strip(), strict=False) for p in raw.split(",") if p.strip())


def _trusted(ip: str, nets: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in n for n in nets)


def client_ip(request: Request) -> str:
    """The real client address, for rate limits and the audit log.

    The browser reaches the API through the Next.js proxy (and in production often a load
    balancer too), so the TCP peer is the proxy. X-Forwarded-For is honoured only when the peer
    is a trusted proxy (TRUSTED_PROXIES), reading right to left and skipping trusted hops, so a
    client can't spoof its address by sending the header itself.
    """
    peer = request.client.host if request.client else "unknown"
    nets = _networks(get_settings().trusted_proxies)
    if not _trusted(peer, nets):
        return peer
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    for hop in reversed(hops):
        if not _trusted(hop, nets):
            try:
                return str(ipaddress.ip_address(hop))
            except ValueError:
                return peer
    return peer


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
