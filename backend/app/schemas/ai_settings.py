from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, SecretStr

Provider = Literal["ollama", "openai", "anthropic", "gemini", "custom"]


class AIModelIn(BaseModel):
    provider: Provider
    model: Annotated[str, Field(min_length=1, max_length=200)]
    base_url: Annotated[str | None, Field(max_length=500)] = None  # ollama / custom only
    # Omit to keep the saved key (same provider). Never echoed back.
    api_key: Annotated[SecretStr | None, Field(max_length=500)] = None
    clear_api_key: bool = False
    disable_thinking: bool = False


class ServerModelOut(BaseModel):
    available: bool
    provider: str | None
    model: str | None


class UserModelOut(BaseModel):
    provider: Provider
    label: str
    model: str
    base_url: str | None
    has_api_key: bool
    api_key_hint: str | None
    disable_thinking: bool
    updated_at: datetime


class AISettingsOut(BaseModel):
    server: ServerModelOut  # the model AutoLife provides, if any
    active: Literal["user", "server", "none"]
    own: UserModelOut | None
    # Whether this server can call private/localhost addresses (local development).
    private_urls_allowed: bool


class AITestOut(BaseModel):
    ok: bool
    message: str
    latency_ms: int
