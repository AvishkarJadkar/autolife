"""The LLM provider interface, model configurations and the factory that builds providers.

A model comes either from the server (.env: AI_PROVIDER, AI_MODEL, ...) or from the user's own
settings ("bring your own model", app/services/ai_settings.py). Both are described by a
ModelConfig, and every provider is built from one, so the rest of the app never cares which.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from app.ai.types import ChatMessage, ProviderNotConfigured, StreamEvent, ToolSpec
from app.core.config import Settings, get_settings


class LLMProvider(Protocol):
    name: str
    model: str

    def stream_chat(
        self,
        *,
        system: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        """Stream one model turn: zero or more TextDelta, then exactly one TurnComplete.

        Raises ProviderError (with a user-safe message) on failure.
        """
        ...


# What users can pick in Settings → AI model. Everything except "anthropic" speaks the
# OpenAI Chat Completions protocol (Gemini through Google's OpenAI-compatible endpoint).
UserProvider = Literal["ollama", "openai", "anthropic", "gemini", "custom"]
PROVIDER_LABELS: dict[str, str] = {
    "ollama": "Ollama",
    "openai": "OpenAI (ChatGPT)",
    "anthropic": "Anthropic (Claude)",
    "gemini": "Google Gemini",
    "custom": "OpenAI-compatible",
}
OFFICIAL_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
}


@dataclass(frozen=True)
class ModelConfig:
    protocol: Literal["anthropic", "openai"]
    model: str
    provider: str  # ollama | openai | anthropic | gemini | custom, or the server's AI_PROVIDER
    source: Literal["server", "user"] = "server"
    api_key: str | None = None
    base_url: str | None = None  # openai protocol only
    reasoning_effort: str | None = None  # openai protocol only
    # Connect only to public addresses (user-supplied URLs on a deployed server).
    public_only: bool = False


@dataclass(frozen=True)
class ProviderStatus:
    configured: bool
    provider: str
    model: str | None
    message: str
    source: Literal["server", "user", "none"] = "server"


def server_status(settings: Settings | None = None) -> ProviderStatus:
    s = settings or get_settings()
    model = s.resolved_ai_model
    if s.ai_provider == "none":
        return ProviderStatus(
            False,
            "none",
            None,
            "No AI model is connected. Add your own in Settings → AI model.",
            source="none",
        )
    if s.ai_provider == "openai" and not model:
        return ProviderStatus(False, "openai", None, "AI_MODEL must be set for AI_PROVIDER=openai.")
    return ProviderStatus(True, s.ai_provider, model, "Connected")


def server_config(settings: Settings | None = None) -> ModelConfig | None:
    """The server-wide model from .env, or None when the server has none."""
    s = settings or get_settings()
    status = server_status(s)
    if not status.configured or status.model is None:
        return None
    if s.ai_provider == "anthropic":
        key = s.anthropic_api_key.get_secret_value() if s.anthropic_api_key else None
        return ModelConfig("anthropic", status.model, "anthropic", api_key=key)
    key = s.openai_api_key.get_secret_value() if s.openai_api_key else None
    return ModelConfig(
        "openai",
        status.model,
        s.ai_provider,
        api_key=key,
        base_url=s.openai_base_url,
        reasoning_effort=s.openai_reasoning_effort,
    )


_override: LLMProvider | None = None


def set_provider_override(provider: LLMProvider | None) -> None:
    """Tests inject a scripted provider here."""
    global _override
    _override = provider


def provider_override() -> LLMProvider | None:
    return _override


def build_provider(config: ModelConfig, settings: Settings | None = None) -> LLMProvider:
    if _override is not None:
        return _override
    s = settings or get_settings()
    if config.protocol == "anthropic":
        from app.ai.anthropic_provider import AnthropicProvider

        return AnthropicProvider(s, config)
    from app.ai.openai_compat import OpenAICompatProvider

    return OpenAICompatProvider(s, config)


def get_server_provider(settings: Settings | None = None) -> LLMProvider:
    if _override is not None:
        return _override
    config = server_config(settings)
    if config is None:
        raise ProviderNotConfigured(server_status(settings).message)
    return build_provider(config, settings)
