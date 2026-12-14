"""Hardening checks: client IP behind proxies, body size cap, secure cookies, outbound guard."""

import httpx
import pytest
from starlette.requests import Request

from app.core.config import Settings, get_settings
from app.core.netguard import is_blocked_ip, public_only_transport
from app.core.rate_limit import client_ip
from app.main import create_app


def _request(peer: str, xff: str | None = None) -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff else []
    return Request({"type": "http", "client": (peer, 1234), "headers": headers})


def test_client_ip_trusts_forwarded_for_only_from_the_proxy():
    # Through the Next.js proxy on this machine: the real client is used.
    assert client_ip(_request("127.0.0.1", "203.0.113.7")) == "203.0.113.7"
    # A client that sends the header itself is ignored (it can't pick its own rate-limit bucket).
    assert client_ip(_request("198.51.100.9", "203.0.113.7")) == "198.51.100.9"
    # A spoofed first hop added by the client is skipped: the right-most untrusted hop wins.
    assert client_ip(_request("127.0.0.1", "1.2.3.4, 203.0.113.7")) == "203.0.113.7"
    assert client_ip(_request("127.0.0.1", "garbage")) == "127.0.0.1"
    assert client_ip(_request("127.0.0.1")) == "127.0.0.1"


async def test_rate_limits_are_per_client_behind_the_proxy(settings):
    """One attacker hammering logins must not lock other users out."""
    low = settings.model_copy(update={"rate_limit_auth_per_minute": 10})
    app = create_app(low, manage_resources=False)
    app.dependency_overrides[get_settings] = lambda: low
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 5000))
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.get("/api/v1/auth/csrf")
        csrf = {"X-CSRF-Token": c.cookies.get("autolife_csrf")}
        for i in range(31):
            await c.post(
                "/api/v1/auth/login",
                json={"email": f"x{i}@example.com", "password": "nope-nope"},
                headers={**csrf, "X-Forwarded-For": "203.0.113.66"},
            )
        blocked = await c.post(
            "/api/v1/auth/login",
            json={"email": "y@example.com", "password": "nope-nope"},
            headers={**csrf, "X-Forwarded-For": "203.0.113.66"},
        )
        assert blocked.status_code == 429
        other = await c.post(
            "/api/v1/auth/login",
            json={"email": "y@example.com", "password": "nope-nope"},
            headers={**csrf, "X-Forwarded-For": "198.51.100.20"},
        )
        assert other.status_code == 401  # a different person is not affected


async def test_oversized_request_body_is_refused(authed):
    r = await authed.post(
        "/api/v1/journal",
        content=b'{"content": "' + b"a" * (3 * 1024 * 1024) + b'"}',
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413


def test_cookies_are_always_secure_in_production():
    base = get_settings()
    prod = Settings(**{**base.model_dump(), "app_env": "production", "cookie_secure": False})
    assert prod.effective_cookie_secure is True
    assert base.model_copy(update={"cookie_secure": False}).effective_cookie_secure is False


@pytest.mark.parametrize(
    "ip,blocked",
    [
        ("127.0.0.1", True),
        ("10.0.0.5", True),
        ("192.168.1.10", True),
        ("169.254.169.254", True),  # cloud metadata
        ("::1", True),
        ("::ffff:127.0.0.1", True),
        ("fd00::1", True),
        ("8.8.8.8", False),
        ("2606:4700:4700::1111", False),
    ],
)
def test_private_addresses_are_blocked(ip, blocked):
    assert is_blocked_ip(ip) is blocked


async def test_public_only_transport_refuses_private_targets_at_connect_time():
    async with httpx.AsyncClient(transport=public_only_transport()) as client:
        for url in ["http://127.0.0.1:9/v1", "http://localhost:9/v1", "http://[::1]:9/"]:
            with pytest.raises(httpx.ConnectError, match="private"):
                await client.get(url)
