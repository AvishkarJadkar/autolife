"""Application settings, loaded from environment variables / .env files."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A rejected setting must not echo values into logs: the input includes every secret.
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"
    log_level: str = "INFO"

    secret_key: str = Field(min_length=16)
    # Send cookies only over HTTPS. Always on in production (see effective_cookie_secure).
    cookie_secure: bool = False
    # Proxies allowed to set X-Forwarded-For (comma-separated IPs/CIDRs): the Next.js server and,
    # in production, your load balancer. Everyone else's header is ignored.
    trusted_proxies: str = "127.0.0.1,::1"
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
    # Sent as reasoning_effort when set. "none" turns off the long hidden "thinking" of local
    # reasoning models (e.g. Qwen 3.5 on Ollama), which otherwise makes replies take minutes.
    # Leave empty for models that don't accept the parameter.
    openai_reasoning_effort: str | None = None
    # Users can connect their own model (Settings → AI model). May its URL point at private or
    # localhost addresses? Default: yes in development (Ollama on this machine), no in production
    # (it would let users make the server call internal services).
    ai_user_urls_allow_private: bool | None = None

    # ── Google (Gmail + Calendar) ──────────────────────────────
    # OAuth web client from Google Cloud Console. Without it, Google features show "requires setup".
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    # Must be registered on the OAuth client.
    # Default: {APP_BASE_URL}/api/v1/integrations/google/callback
    google_redirect_uri: str | None = None
    # Fernet key(s) for OAuth tokens at rest; comma-separated, newest first, for rotation.
    token_encryption_key: SecretStr | None = None
    google_calendar_sync_minutes: int = 1
    # Offer Gmail through Google sign-in. Off by default: Gmail's scopes are "restricted", so a
    # public app needs Google's paid security assessment for them, and leaving them out lets the
    # app pass Google's free verification with Calendar alone. Turn on for a personal install
    # whose OAuth app stays in Testing mode, or once the assessment is done.
    google_gmail_enabled: bool = False

    # ── Email (SMTP) ───────────────────────────────────────────
    # Outgoing mail for address verification and email notifications. Without SMTP_HOST and
    # SMTP_FROM, email notifications are unavailable and the setting says so.
    smtp_host: str | None = None
    smtp_port: int = 587
    # starttls (port 587), ssl (port 465) or none (local test servers only)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    # Sender, e.g. "Autolife <no-reply@example.com>"
    smtp_from: str | None = None
    smtp_timeout_seconds: float = 20

    session_cookie_name: str = "autolife_session"
    csrf_cookie_name: str = "autolife_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    @field_validator("secret_key")
    @classmethod
    def _reject_placeholder(cls, v: str) -> str:
        if v.startswith("change-me"):
            raise ValueError("SECRET_KEY must be set to a real random value (see .env.example)")
        return v

    @model_validator(mode="after")
    def _production_safety(self) -> "Settings":
        """Refuse to start in production with settings that would quietly weaken security."""
        if not self.is_production:
            return self
        if len(self.secret_key) < 32:
            # It signs session hashes and email-confirmation links; a short key can be guessed.
            raise ValueError(
                "In production SECRET_KEY must be at least 32 characters. Generate one with: "
                'python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        if not self.app_base_url.lower().startswith("https://"):
            # Links in emails and the Google redirect must not go over plain HTTP.
            raise ValueError("In production APP_BASE_URL must start with https://")
        return self

    @property
    def resolved_ai_model(self) -> str | None:
        if self.ai_model:
            return self.ai_model
        return {"anthropic": "claude-opus-5-5"}.get(self.ai_provider)

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def resolved_google_redirect_uri(self) -> str:
        return self.google_redirect_uri or (
            f"{self.app_base_url.rstrip('/')}/api/v1/integrations/google/callback"
        )

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host and self.smtp_from)

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def effective_cookie_secure(self) -> bool:
        return self.cookie_secure or self.is_production


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
