"""Claude through the official Anthropic SDK.

* Adaptive thinking with an explicit effort level; thinking text is not displayed.
* Server-side refusal fallbacks ("default" routing) on the models that support them.
* The system prompt and tool list are constant, and each assistant turn's raw content
  (thinking blocks included) is replayed unchanged, so the history stays append-only:
  thinking blocks stay valid and the prompt cache keeps hitting.
* Tools stream their input eagerly; the orchestrator validates every input with Pydantic
  before anything runs.
"""

import json
import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any

import anthropic

from app.ai.provider import ModelConfig
from app.ai.types import (
    ChatMessage,
    ProviderError,
    ProviderNotConfigured,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolSpec,
    TurnComplete,
)
from app.core.config import Settings

logger = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept `fallbacks: "default"`.
_FALLBACK_MODELS = {
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
}
# Older models that take neither adaptive thinking nor effort.
_LEGACY_PREFIXES = ("claude-haiku-4", "claude-3", "claude-sonnet-4-5", "claude-opus-4-5")
# Helper fields the SDK adds to parsed blocks; they are not part of the wire format.
_LOCAL_KEYS = {"parsed_output"}


def _stop_reason(value: str | None) -> Any:
    if value in ("end_turn", "tool_use", "max_tokens", "refusal"):
        return value
    if value == "stop_sequence":
        return "end_turn"
    return "other"


def _dump_block(block: Any) -> dict[str, Any]:
    data = block.model_dump(mode="json", by_alias=True, exclude_none=True)
    return {k: v for k, v in data.items() if k not in _LOCAL_KEYS}


def to_anthropic_messages(messages: Sequence[ChatMessage]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def push(role: str, content: list[dict[str, Any]]) -> None:
        if not content:
            return
        if out and out[-1]["role"] == role:
            out[-1]["content"] = [*out[-1]["content"], *content]
        else:
            out.append({"role": role, "content": content})

    for m in messages:
        if m.role == "user":
            blocks: list[dict[str, Any]] = []
            if m.context:
                blocks.append({"type": "text", "text": m.context})
            blocks.append({"type": "text", "text": m.text or "(empty message)"})
            push("user", blocks)
        elif m.role == "event":
            push("user", [{"type": "text", "text": f"[App event] {m.text}"}])
        elif m.role == "tool":
            push(
                "user",
                [
                    {
                        "type": "tool_result",
                        "tool_use_id": r.tool_use_id,
                        "content": r.content,
                        "is_error": r.is_error,
                    }
                    for r in m.tool_results
                ],
            )
        else:  # assistant
            state = m.provider_state or {}
            if state.get("provider") == "anthropic" and state.get("content"):
                push("assistant", list(state["content"]))
                continue
            blocks = []
            if m.text:
                blocks.append({"type": "text", "text": m.text})
            for c in m.tool_calls:
                blocks.append(
                    {"type": "tool_use", "id": c.id, "name": c.name, "input": c.input or {}}
                )
            push("assistant", blocks or [{"type": "text", "text": "…"}])
    return out


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, settings: Settings, config: ModelConfig):
        self.model = config.model
        self.settings = settings
        if config.source == "user" and not config.api_key:
            # A user's own model must use the user's key, never the server's credentials.
            raise ProviderNotConfigured("Add your Anthropic API key in Settings → AI model.")
        # For the server's model with no key in settings, the SDK falls back to its own
        # credential chain (ANTHROPIC_API_KEY, `ant auth login` profiles, workload identity).
        self.client = anthropic.AsyncAnthropic(
            api_key=config.api_key or None, timeout=settings.ai_request_timeout_seconds
        )

    def _request_options(self) -> dict[str, Any]:
        opts: dict[str, Any] = {}
        legacy = self.model.startswith(_LEGACY_PREFIXES)
        if not legacy:
            opts["thinking"] = {"type": "adaptive"}
            opts["output_config"] = {"effort": self.settings.ai_effort}
        if self.model in _FALLBACK_MODELS:
            opts["betas"] = [FALLBACK_BETA]
            opts["fallbacks"] = "default"
        return opts

    async def stream_chat(
        self,
        *,
        system: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        tool_defs = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.input_schema,
                "eager_input_streaming": True,
            }
            for t in tools
        ]
        try:
            async with self.client.beta.messages.stream(
                model=self.model,
                max_tokens=max_tokens or self.settings.ai_max_output_tokens,
                system=system,
                messages=to_anthropic_messages(messages),  # type: ignore[arg-type]
                tools=tool_defs,  # type: ignore[arg-type]
                cache_control={"type": "ephemeral"},
                **self._request_options(),
            ) as stream:
                async for event in stream:
                    if event.type == "text":
                        yield TextDelta(event.text)
                final = await stream.get_final_message()
        except ValueError as exc:
            # Raised while iterating when a streamed tool input is not parseable JSON.
            logger.warning("claude produced unparseable tool input: %s", exc)
            raise ProviderError(
                "The model produced a malformed action. Retrying.",
                code="ai_malformed_tool_input",
                retryable=True,
            ) from exc
        except anthropic.AuthenticationError as exc:
            raise ProviderError(
                "The Anthropic API rejected the server's credentials. Check ANTHROPIC_API_KEY.",
                code="ai_auth_failed",
            ) from exc
        except anthropic.PermissionDeniedError as exc:
            raise ProviderError(
                f"This Anthropic account cannot use {self.model}.", code="ai_permission_denied"
            ) from exc
        except anthropic.NotFoundError as exc:
            raise ProviderError(
                f"Model {self.model} was not found. Check AI_MODEL.", code="ai_model_not_found"
            ) from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError(
                "The AI provider is rate limiting requests. Try again in a minute.",
                code="ai_rate_limited",
            ) from exc
        except anthropic.BadRequestError as exc:
            logger.error("anthropic rejected request: %s", exc.message)
            raise ProviderError(
                "The AI provider rejected the request.", code="ai_bad_request"
            ) from exc
        except anthropic.APIStatusError as exc:
            logger.error("anthropic error %s: %s", exc.status_code, exc.message)
            raise ProviderError(
                "The AI provider returned an error. Try again shortly.",
                code="ai_provider_error",
                retryable=exc.status_code >= 500,
            ) from exc
        except anthropic.APIConnectionError as exc:
            logger.error("anthropic connection error: %s", exc)
            raise ProviderError(
                "Could not reach the AI provider. Check the server's network connection.",
                code="ai_unreachable",
            ) from exc

        text_parts: list[str] = []
        calls: list[ToolCall] = []
        for block in final.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                raw_input = block.input
                calls.append(
                    ToolCall(
                        id=block.id,
                        name=block.name,
                        input=raw_input if isinstance(raw_input, dict) else None,
                        raw_arguments=None
                        if isinstance(raw_input, dict)
                        else json.dumps(raw_input, default=str),
                    )
                )
        refusal = None
        if final.stop_reason == "refusal":
            details = getattr(final, "stop_details", None)
            refusal = getattr(details, "explanation", None) or "The model declined this request."
        usage = final.usage
        yield TurnComplete(
            text="".join(text_parts),
            tool_calls=calls,
            stop_reason=_stop_reason(final.stop_reason),
            provider_state={
                "provider": "anthropic",
                "model": final.model,
                "content": [_dump_block(b) for b in final.content],
            },
            model=final.model,
            input_tokens=getattr(usage, "input_tokens", None),
            output_tokens=getattr(usage, "output_tokens", None),
            refusal_detail=refusal,
        )
