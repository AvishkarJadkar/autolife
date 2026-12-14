"""Per-user AI model settings ("bring your own model") and model resolution.

Every AI feature asks `get_user_provider(db, user_id)` for its model: the user's own model if they
set one in Settings → AI model, otherwise the server's (.env), otherwise "not configured".

Security:
- API keys are encrypted at rest (Fernet) and never returned; the browser only sees a hint.
- A user's own model never falls back to the server's credentials.
- Base URLs are user input that the *server* will call, so they are checked against
  server-side request forgery: in production, addresses that resolve to private, loopback,
  link-local or reserved networks are refused (and re-checked at every use, against DNS
  rebinding), and plain http is only allowed where private addresses are.
"""

import asyncio
import ipaddress
import logging
import socket
import time
import uuid
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.provider import (
    OFFICIAL_BASE_URLS,
    PROVIDER_LABELS,
    LLMProvider,
    ModelConfig,
    ProviderStatus,
    build_provider,
    provider_override,
    server_config,
    server_status,
)
from app.ai.types import ChatMessage, ProviderError, ProviderNotConfigured, TurnComplete
from app.core.config import Settings, get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError
from app.models import UserAISettings
from app.schemas.ai_settings import (
    AIModelIn,
    AISettingsOut,
    AITestOut,
    ServerModelOut,
    UserModelOut,
)
from app.services.context import UserContext, record

logger = logging.getLogger(__name__)

NEEDS_KEY = {"openai", "anthropic", "gemini"}
NEEDS_URL = {"ollama", "custom"}


class UnsafeModelURL(AppError):
    status_code = 422
    code = "unsafe_model_url"


def private_urls_allowed(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    if s.ai_user_urls_allow_private is not None:
        return s.ai_user_urls_allow_private
    return not s.is_production  # local development: Ollama on localhost is the common case


def _blocked(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


async def check_model_url(url: str, settings: Settings | None = None) -> str:
    """Returns the normalised base URL or raises UnsafeModelURL."""
    parts = urlsplit(url.strip())
    allow_private = private_urls_allowed(settings)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeModelURL("Enter a full URL, like http://localhost:11434/v1.")
    if parts.username or parts.password:
        raise UnsafeModelURL("Put the API key in the API key field, not in the URL.")
    if parts.scheme == "http" and not allow_private:
        raise UnsafeModelURL("Use an https:// address.")
    if not allow_private:
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(
                parts.hostname, parts.port or (443 if parts.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )  # fmt: skip
        except OSError as exc:
            raise UnsafeModelURL(f"Couldn't find the server {parts.hostname}.") from exc
        for info in infos:
            if _blocked(ipaddress.ip_address(info[4][0])):
                raise UnsafeModelURL(
                    "That address is on a private network, which this server can't reach. "
                    "Use a public https address (for Ollama on your computer, a tunnel such as "
                    "Cloudflare Tunnel or ngrok)."
                )
    return url.strip().rstrip("/")


# ── resolution ──────────────────────────────────────────────────────────────


async def _get(db: AsyncSession, user_id: uuid.UUID) -> UserAISettings | None:
    return (
        await db.execute(select(UserAISettings).where(UserAISettings.user_id == user_id))
    ).scalar_one_or_none()


async def _user_config(row: UserAISettings) -> ModelConfig:
    base = OFFICIAL_BASE_URLS.get(row.provider) or row.base_url
    if row.provider in NEEDS_URL:
        base = await check_model_url(row.base_url or "")  # re-checked at use (DNS rebinding)
    return ModelConfig(
        protocol="anthropic" if row.provider == "anthropic" else "openai",
        model=row.model,
        provider=row.provider,
        source="user",
        api_key=decrypt(row.api_key_enc) if row.api_key_enc else None,
        base_url=base,
        reasoning_effort="none" if row.disable_thinking and row.provider != "anthropic" else None,
    )


async def model_config_for(db: AsyncSession, user_id: uuid.UUID) -> ModelConfig | None:
    row = await _get(db, user_id)
    if row is not None:
        return await _user_config(row)
    return server_config()


async def get_user_provider(db: AsyncSession, user_id: uuid.UUID) -> LLMProvider:
    """The model every AI feature should use for this user."""
    override = provider_override()
    if override is not None:
        return override
    config = await model_config_for(db, user_id)
    if config is None:
        raise ProviderNotConfigured(server_status().message)
    return build_provider(config)


async def status_for(db: AsyncSession, user_id: uuid.UUID) -> ProviderStatus:
    if provider_override() is not None:
        return ProviderStatus(True, "test", "scripted", "Connected")
    row = await _get(db, user_id)
    if row is not None:
        return ProviderStatus(True, row.provider, row.model, "Connected", source="user")
    return server_status()


# ── settings CRUD ───────────────────────────────────────────────────────────


def _out(row: UserAISettings | None) -> AISettingsOut:
    server = server_status()
    return AISettingsOut(
        server=ServerModelOut(
            available=server.configured,
            provider=server.provider if server.configured else None,
            model=server.model if server.configured else None,
        ),
        active="user" if row else ("server" if server.configured else "none"),
        own=UserModelOut(
            provider=row.provider,  # type: ignore[arg-type]
            label=PROVIDER_LABELS[row.provider],
            model=row.model,
            base_url=row.base_url,
            has_api_key=bool(row.api_key_enc),
            api_key_hint=row.api_key_hint,
            disable_thinking=row.disable_thinking,
            updated_at=row.updated_at,
        )
        if row
        else None,
        private_urls_allowed=private_urls_allowed(),
    )


async def get_settings_out(db: AsyncSession, user_id: uuid.UUID) -> AISettingsOut:
    return _out(await _get(db, user_id))


async def _validated(
    data: AIModelIn, existing: UserAISettings | None
) -> tuple[ModelConfig, str | None]:
    """Builds the config the input describes. Returns it with the key to store (or None to keep)."""
    base_url: str | None = None
    if data.provider in NEEDS_URL:
        if not data.base_url:
            raise AppError("Enter the server URL.", code="validation_error")
        base_url = await check_model_url(data.base_url)
    same_provider = existing is not None and existing.provider == data.provider
    new_key = data.api_key.get_secret_value().strip() if data.api_key else None
    key = new_key or (
        decrypt(existing.api_key_enc) if same_provider and existing.api_key_enc else None
    )
    if data.provider in NEEDS_KEY and not key:
        raise AppError(
            f"Enter your {PROVIDER_LABELS[data.provider]} API key.", code="validation_error"
        )
    config = ModelConfig(
        protocol="anthropic" if data.provider == "anthropic" else "openai",
        model=data.model.strip(),
        provider=data.provider,
        source="user",
        api_key=key,
        base_url=OFFICIAL_BASE_URLS.get(data.provider) or base_url,
        reasoning_effort="none" if data.disable_thinking and data.provider != "anthropic" else None,
    )
    return config, new_key


async def save(db: AsyncSession, ctx: UserContext, data: AIModelIn) -> AISettingsOut:
    row = await _get(db, ctx.user_id)
    _config, new_key = await _validated(data, row)
    if row is None:
        row = UserAISettings(user_id=ctx.user_id, provider=data.provider, model="")
        db.add(row)
    elif row.provider != data.provider:
        row.api_key_enc = row.api_key_hint = None  # a key never carries over to another service
    row.provider = data.provider
    row.model = data.model.strip()
    row.base_url = (
        data.base_url.strip().rstrip("/") if data.provider in NEEDS_URL and data.base_url else None
    )
    row.disable_thinking = data.disable_thinking
    if new_key:
        row.api_key_enc = encrypt(new_key)
        row.api_key_hint = f"…{new_key[-4:]}" if len(new_key) >= 8 else "set"
    elif data.clear_api_key:
        row.api_key_enc = row.api_key_hint = None
    await db.flush()
    await db.refresh(row)
    await record(
        db, ctx, "ai.model_saved", entity_type="ai_settings",
        data={"provider": row.provider, "model": row.model},
    )  # fmt: skip
    logger.info("user %s set AI model %s/%s", ctx.user_id, row.provider, row.model)
    return _out(row)


async def remove(db: AsyncSession, ctx: UserContext) -> AISettingsOut:
    row = await _get(db, ctx.user_id)
    if row is not None:
        await db.delete(row)
        await db.flush()
        await record(db, ctx, "ai.model_removed", entity_type="ai_settings", data={})
    return _out(None)


async def test(db: AsyncSession, ctx: UserContext, data: AIModelIn) -> AITestOut:
    """Sends a tiny prompt with the given (unsaved) settings and reports what happened."""
    config, _ = await _validated(data, await _get(db, ctx.user_id))
    started = time.monotonic()
    try:
        provider = build_provider(config)
        final: TurnComplete | None = None
        async for event in provider.stream_chat(
            system="You are a connection test. Reply with exactly: OK",
            messages=[ChatMessage(role="user", text="Reply with exactly: OK")],
            tools=[],
            max_tokens=200,
        ):
            if isinstance(event, TurnComplete):
                final = event
    except ProviderError as exc:
        return AITestOut(ok=False, message=exc.message, latency_ms=_ms(started))
    reply = (final.text if final else "").strip()
    return AITestOut(
        ok=True,
        message=f"Connected. The model replied: “{reply[:80]}”" if reply else "Connected.",
        latency_ms=_ms(started),
    )


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)
