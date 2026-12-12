"""Application settings, loaded from environment variables / .env files."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"
    log_level: str = "INFO"

    secret_key: str = Field(min_length=16)
    cookie_secure: bool = False
    session_ttl_days: int = 30

    database_url: str = "postgresql+asyncpg://autolife:autolife@localhost:5432/autolife"
    test_database_url: str = "postgresql+asyncpg://autolife:autolife@localhost:5432/autolife_test"
    redis_url: str = "redis://localhost:6379/0"
    test_redis_url: str = "redis://localhost:6379/15"

    rate_limit_auth_per_minute: int = 10
    worker_poll_seconds: float = 15.0

    # ── AI ─────────────────────────────────────────────────────
    # none: assistant disabled (the UI says so). anthropic: Claude via the Anthropic SDK.
    # openai: any OpenAI-compatible Chat Completions API (OpenAI, OpenRouter, Groq, Ollama…).
    ai_provider: Literal["none", "anthropic", "openai"] = "none"
    ai_model: str | None = None
    ai_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    ai_max_output_tokens: int = 16_000
    ai_max_tool_rounds: int = 8
    ai_request_timeout_seconds: float = 120.0
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"

    session_cookie_name: str = "autolife_session"
    csrf_cookie_name: str = "autolife_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    @field_validator("secret_key")
    @classmethod
    def _reject_placeholder(cls, v: str) -> str:
        if v.startswith("change-me"):
            raise ValueError("SECRET_KEY must be set to a real random value (see .env.example)")
        return v

    @property
    def resolved_ai_model(self) -> str | None:
        if self.ai_model:
            return self.ai_model
        return {"anthropic": "claude-opus-5-5"}.get(self.ai_provider)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
