"""Shared HTTP plumbing for Google APIs.

All Google traffic goes through `google_client()`, so tests can swap the transport for a fake
Google (tests/fake_google.py) and nothing ever reaches the network by accident.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx

from app.core.errors import AppError

logger = logging.getLogger(__name__)

_transport: httpx.AsyncBaseTransport | None = None
TIMEOUT = httpx.Timeout(30.0, connect=10.0)


def set_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """Tests only: route Google calls to an in-process fake."""
    global _transport
    _transport = transport


# One long-lived client per event loop: connections to Google are kept alive and reused, which
# saves a TCP + TLS handshake (often 200-500 ms) on every Gmail/Calendar call.
_shared: tuple[asyncio.AbstractEventLoop, httpx.AsyncClient] | None = None
LIMITS = httpx.Limits(max_connections=40, max_keepalive_connections=20, keepalive_expiry=60)


def _shared_client() -> httpx.AsyncClient:
    global _shared
    loop = asyncio.get_running_loop()
    if _shared is None or _shared[0] is not loop or _shared[1].is_closed:
        _shared = (loop, httpx.AsyncClient(timeout=TIMEOUT, limits=LIMITS))
    return _shared[1]


async def close_google_client() -> None:
    global _shared
    if _shared is not None:
        client, _shared = _shared[1], None
        await client.aclose()


@asynccontextmanager
async def google_client() -> AsyncIterator[httpx.AsyncClient]:
    if _transport is not None:  # tests: a fresh client on the fake transport
        async with httpx.AsyncClient(transport=_transport, timeout=TIMEOUT) as client:
            yield client
        return
    yield _shared_client()


class GoogleError(AppError):
    """A Google API call failed. The message is safe to show to the user."""

    status_code = 502
    code = "google_error"

    def __init__(self, message: str, *, status: int | None = None, code: str | None = None):
        super().__init__(message, code=code)
        self.status = status


class GoogleAuthError(GoogleError):
    """The grant is no longer valid (revoked, expired, scopes removed): reconnect needed."""

    status_code = 409
    code = "google_reauth_required"


def _reason(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:200]
    err = body.get("error")
    if isinstance(err, dict):
        return str(err.get("message") or err.get("status") or "")[:300]
    return str(body.get("error_description") or err or "")[:300]


def raise_for_google(resp: httpx.Response, what: str) -> None:
    if resp.is_success:
        return
    reason = _reason(resp)
    logger.warning("Google %s failed: HTTP %s %s", what, resp.status_code, reason)
    if resp.status_code == 401:
        raise GoogleAuthError("Google rejected the saved sign-in. Reconnect your Google account.")
    if resp.status_code == 403:
        lowered = reason.lower()
        if "insufficient" in lowered or "scope" in lowered:
            raise GoogleAuthError(
                "AutoLife doesn't have permission for this. Reconnect Google and allow access.",
                status=403,
            )
        if "has not been used" in lowered or "disabled" in lowered:
            raise GoogleError(
                "This Google API isn't enabled for the app's Google Cloud project.", status=403
            )
        if "rate" in lowered or "quota" in lowered:
            raise GoogleError("Google's rate limit was hit. Try again in a minute.", status=429)
        raise GoogleError(f"Google refused to {what}: {reason}", status=403)
    if resp.status_code == 404:
        raise GoogleError(
            f"Google couldn't find that ({what}).", status=404, code="google_not_found"
        )
    if resp.status_code == 410:
        raise GoogleError("Google says this data is gone.", status=410, code="google_gone")
    if resp.status_code == 429:
        raise GoogleError("Google's rate limit was hit. Try again in a minute.", status=429)
    if resp.status_code >= 500:
        raise GoogleError("Google is having trouble right now. Try again shortly.", status=503)
    raise GoogleError(f"Google couldn't {what}: {reason}", status=resp.status_code)


async def request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    token: str,
    what: str,
    **kwargs: Any,
) -> httpx.Response:
    try:
        resp = await client.request(
            method, url, headers={"Authorization": f"Bearer {token}"}, **kwargs
        )
    except httpx.TimeoutException as exc:
        raise GoogleError("Google took too long to respond.", code="google_timeout") from exc
    except httpx.HTTPError as exc:
        logger.warning("Google %s: network error %s", what, exc)
        raise GoogleError("Couldn't reach Google. Check the server's connection.") from exc
    raise_for_google(resp, what)
    return resp
