"""The LLM provider interface and the factory that picks one from settings."""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Protocol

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


@dataclass(frozen=True)
class ProviderStatus:
    configured: bool
    provider: str
    model: str | None
    message: str


def provider_status(settings: Settings | None = None) -> ProviderStatus:
    s = settings or get_settings()
    model = s.resolved_ai_model
    if s.ai_provider == "none":
        return ProviderStatus(
            False, "none", None, "No AI model is connected. Set AI_PROVIDER in the server .env."
        )
    if s.ai_provider == "openai" and not model:
        return ProviderStatus(False, "openai", None, "AI_MODEL must be set for AI_PROVIDER=openai.")
    return ProviderStatus(True, s.ai_provider, model, "Connected")


_override: LLMProvider | None = None


def set_provider_override(provider: LLMProvider | None) -> None:
    """Tests inject a scripted provider here."""
    global _override
    _override = provider


def get_provider(settings: Settings | None = None) -> LLMProvider:
    if _override is not None:
        return _override
    s = settings or get_settings()
    status = provider_status(s)
    if not status.configured or status.model is None:
        raise ProviderNotConfigured(status.message)
    if s.ai_provider == "anthropic":
        from app.ai.anthropic_provider import AnthropicProvider

        return AnthropicProvider(s, status.model)
    from app.ai.openai_compat import OpenAICompatProvider

    return OpenAICompatProvider(s, status.model)


def is_available() -> bool:
    return _override is not None or provider_status().configured
