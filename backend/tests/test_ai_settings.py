"""Bring-your-own AI model: settings, key handling, URL safety and per-user resolution."""

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from app.ai.provider import ModelConfig, build_provider
from app.ai.types import ProviderNotConfigured
from app.core.config import get_settings
from app.db.session import session_scope
from app.models import User, UserAISettings
from app.services.ai_settings import model_config_for
from tests.conftest import make_client, signup

API = "/api/v1"
KEY = "sk-test-1234567890abcd"


@pytest.fixture
def crypto(monkeypatch, settings):
    key = SecretStr(Fernet.generate_key().decode())
    for target in (get_settings(), settings):
        monkeypatch.setattr(target, "token_encryption_key", key)


@pytest.fixture
def production_urls(monkeypatch, settings):
    for target in (get_settings(), settings):
        monkeypatch.setattr(target, "ai_user_urls_allow_private", False)


async def user_id(email: str):
    async with session_scope(system=True) as db:
        return (await db.execute(select(User.id).where(User.email == email))).scalar_one()


async def test_defaults_to_server_model(authed):
    r = await authed.get(f"{API}/me/ai")
    assert r.status_code == 200
    body = r.json()
    assert body["own"] is None and body["active"] == "none"  # tests run with AI_PROVIDER=none
    assert body["private_urls_allowed"] is True  # development
    s = (await authed.get(f"{API}/assistant/status")).json()
    assert s["configured"] is False and "Settings → AI model" in s["message"]


async def test_connect_ollama_on_this_machine(authed):
    r = await authed.put(
        f"{API}/me/ai",
        json={
            "provider": "ollama",
            "model": "qwen3.5:4b",
            "base_url": "http://localhost:11434/v1/",
            "disable_thinking": True,
        },
    )
    assert r.status_code == 200, r.text
    own = r.json()["own"]
    assert r.json()["active"] == "user"
    assert own["base_url"] == "http://localhost:11434/v1" and own["has_api_key"] is False
    s = (await authed.get(f"{API}/assistant/status")).json()
    assert s["configured"] is True and s["provider"] == "ollama" and s["model"] == "qwen3.5:4b"

    async with session_scope(system=True) as db:
        config = await model_config_for(db, await user_id("ada@example.com"))
    assert config is not None and config.source == "user" and config.protocol == "openai"
    assert config.reasoning_effort == "none" and config.api_key is None


async def test_api_key_is_encrypted_and_never_returned(authed, crypto):
    r = await authed.put(f"{API}/me/ai", json={"provider": "openai", "model": "gpt-x"})
    assert r.status_code == 400 and "API key" in r.json()["error"]["message"]

    r = await authed.put(
        f"{API}/me/ai", json={"provider": "openai", "model": "gpt-x", "api_key": KEY}
    )
    assert r.status_code == 200, r.text
    assert KEY not in r.text and r.json()["own"]["api_key_hint"] == "…abcd"
    async with session_scope(system=True) as db:
        row = (await db.execute(select(UserAISettings))).scalar_one()
    assert row.api_key_enc and KEY not in row.api_key_enc

    # Saving again without a key keeps it; the official URL is used.
    r = await authed.put(f"{API}/me/ai", json={"provider": "openai", "model": "gpt-y"})
    assert r.json()["own"]["has_api_key"] is True
    async with session_scope(system=True) as db:
        config = await model_config_for(db, row.user_id)
    assert config.api_key == KEY and config.base_url == "https://api.openai.com/v1"

    # A key never carries over to a different service.
    r = await authed.put(f"{API}/me/ai", json={"provider": "gemini", "model": "gemini-x"})
    assert r.status_code == 400

    r = await authed.delete(f"{API}/me/ai")
    assert r.json()["own"] is None
    async with session_scope(system=True) as db:
        assert (await db.execute(select(UserAISettings))).scalar_one_or_none() is None


async def test_private_urls_blocked_in_production(authed, production_urls):
    for url in [
        "http://localhost:11434/v1",
        "https://127.0.0.1/v1",
        "https://10.1.2.3/v1",
        "https://169.254.169.254/latest",
        "https://[::1]/v1",
        "http://8.8.8.8/v1",  # plain http
        "https://user:pw@8.8.8.8/v1",
        "ftp://8.8.8.8",
    ]:
        r = await authed.put(
            f"{API}/me/ai", json={"provider": "custom", "model": "m", "base_url": url}
        )
        assert r.status_code == 422, (url, r.text)
        assert r.json()["error"]["code"] == "unsafe_model_url"
    r = await authed.put(
        f"{API}/me/ai", json={"provider": "custom", "model": "m", "base_url": "https://8.8.8.8/v1"}
    )
    assert r.status_code == 200, r.text
    assert (await authed.get(f"{API}/me/ai")).json()["private_urls_allowed"] is False


async def test_test_endpoint_reports_failure_honestly(authed):
    body = {"provider": "custom", "model": "m", "base_url": "http://127.0.0.1:9/v1"}
    r = await authed.post(f"{API}/me/ai/test", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is False and "reach" in r.json()["message"]
    # Testing doesn't save anything.
    assert (await authed.get(f"{API}/me/ai")).json()["own"] is None


def test_users_own_claude_never_uses_server_credentials():
    config = ModelConfig("anthropic", "claude-opus-5-5", "anthropic", source="user")
    with pytest.raises(ProviderNotConfigured):
        build_provider(config)


async def test_settings_are_per_user(app):
    async with make_client(app) as a, make_client(app) as b:
        await signup(a, "a@example.com")
        await signup(b, "b@example.com")
        await a.put(
            f"{API}/me/ai",
            json={"provider": "ollama", "model": "llama", "base_url": "http://localhost:11434/v1"},
        )
        assert (await b.get(f"{API}/me/ai")).json()["own"] is None
        assert (await b.get(f"{API}/assistant/status")).json()["configured"] is False
        assert (await a.get(f"{API}/assistant/status")).json()["configured"] is True


def test_provider_errors_explain_the_reason(settings):
    from app.ai.openai_compat import OpenAICompatProvider

    detail = (
        '{"error":{"message":"Reasoning is mandatory for this endpoint and cannot be disabled."}}'
    )
    config = ModelConfig(
        "openai", "m:free", "custom", source="user",
        base_url="https://openrouter.ai/api/v1", reasoning_effort="none",
    )  # fmt: skip
    err = OpenAICompatProvider(settings, config)._status_error(400, detail)
    assert "Skip thinking" in err.message and "mandatory" in err.message
    err = OpenAICompatProvider(settings, config)._status_error(400, '{"error":{"message":"Bad x"}}')
    assert err.message == "The AI provider returned an error: Bad x"
    err = OpenAICompatProvider(settings, config)._status_error(502, "<html>oops</html>")
    assert err.message == "The AI provider returned an error. Try again shortly."
