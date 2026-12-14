"""Any OpenAI-compatible Chat Completions endpoint (OpenAI, OpenRouter, Groq, Ollama, …).

Uses plain httpx with server-sent events, so no vendor SDK is needed.
"""

import json
import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx

from app.ai.provider import ModelConfig
from app.ai.types import (
    ChatMessage,
    ProviderError,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolSpec,
    TurnComplete,
)
from app.core.config import Settings
from app.core.netguard import public_only_transport

logger = logging.getLogger(__name__)


def to_openai_messages(system: str, messages: Sequence[ChatMessage]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for m in messages:
        if m.role == "user":
            text = m.text or "(empty message)"
            out.append({"role": "user", "content": f"{m.context}\n\n{text}" if m.context else text})
        elif m.role == "event":
            out.append({"role": "user", "content": f"[App event] {m.text}"})
        elif m.role == "tool":
            for r in m.tool_results:
                content = f"ERROR: {r.content}" if r.is_error else r.content
                out.append({"role": "tool", "tool_call_id": r.tool_use_id, "content": content})
        else:
            msg: dict[str, Any] = {"role": "assistant", "content": m.text or None}
            if m.tool_calls:
                msg["tool_calls"] = [
                    {
                        "id": c.id,
                        "type": "function",
                        "function": {
                            "name": c.name,
                            "arguments": c.raw_arguments
                            if c.input is None and c.raw_arguments
                            else json.dumps(c.input or {}),
                        },
                    }
                    for c in m.tool_calls
                ]
            out.append(msg)
    return out


class _ThinkFilter:
    """Hides <think>…</think> spans some open models emit inline with the answer."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buf = ""
        self.inside = False

    def feed(self, chunk: str) -> str:
        self.buf += chunk
        out = []
        while self.buf:
            tag = self.CLOSE if self.inside else self.OPEN
            idx = self.buf.find(tag)
            if idx >= 0:
                if not self.inside:
                    out.append(self.buf[:idx])
                self.buf = self.buf[idx + len(tag) :]
                self.inside = not self.inside
                continue
            # Keep a possible partial tag at the end for the next chunk.
            keep = 0
            for n in range(min(len(tag) - 1, len(self.buf)), 0, -1):
                if tag.startswith(self.buf[-n:]):
                    keep = n
                    break
            emit = self.buf[: len(self.buf) - keep]
            if not self.inside:
                out.append(emit)
            self.buf = self.buf[len(self.buf) - keep :]
            break
        return "".join(out)

    def flush(self) -> str:
        rest, self.buf = ("" if self.inside else self.buf), ""
        return rest


_FINISH = {"stop": "end_turn", "tool_calls": "tool_use", "length": "max_tokens"}


class OpenAICompatProvider:
    name = "openai"

    def __init__(self, settings: Settings, config: ModelConfig):
        self.model = config.model
        self.settings = settings
        self.base_url = (config.base_url or "").rstrip("/")
        self.reasoning_effort = config.reasoning_effort
        self.public_only = config.public_only
        key = config.api_key or ""
        self.headers = {"Authorization": f"Bearer {key}"} if key else {}

    async def stream_chat(
        self,
        *,
        system: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": to_openai_messages(system, messages),
            "stream": True,
            "max_tokens": max_tokens or self.settings.ai_max_output_tokens,
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.input_schema,
                    },
                }
                for t in tools
            ]
        text: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        finish: str | None = None
        think = _ThinkFilter()
        timeout = httpx.Timeout(self.settings.ai_request_timeout_seconds, connect=10)
        try:
            async with (
                httpx.AsyncClient(
                    timeout=timeout,
                    transport=public_only_transport() if self.public_only else None,
                    trust_env=not self.public_only,
                ) as client,
                client.stream(
                    "POST", f"{self.base_url}/chat/completions", json=body, headers=self.headers
                ) as resp,
            ):
                if resp.status_code >= 400:
                    detail = (await resp.aread()).decode("utf-8", "replace")[:500]
                    raise self._status_error(resp.status_code, detail)
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        logger.warning("skipping malformed stream chunk: %.200s", data)
                        continue
                    if chunk.get("error"):
                        raise ProviderError(
                            f"The AI provider reported an error: {chunk['error']}",
                            code="ai_provider_error",
                        )
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            visible = think.feed(delta["content"])
                            if visible:
                                text.append(visible)
                                yield TextDelta(visible)
                        for tc in delta.get("tool_calls") or []:
                            slot = calls.setdefault(
                                tc.get("index", len(calls)), {"id": "", "name": "", "args": ""}
                            )
                            slot["id"] = tc.get("id") or slot["id"]
                            fn = tc.get("function") or {}
                            slot["name"] = fn.get("name") or slot["name"]
                            slot["args"] += fn.get("arguments") or ""
                        if choice.get("finish_reason"):
                            finish = choice["finish_reason"]
        except httpx.TimeoutException as exc:
            raise ProviderError(
                "The AI provider took too long to respond.", code="ai_timeout"
            ) from exc
        except httpx.TransportError as exc:
            logger.error("openai-compatible connection error: %s", exc)
            raise ProviderError(
                f"Could not reach the AI provider at {self.base_url}.", code="ai_unreachable"
            ) from exc
        tail = think.flush()
        if tail:
            text.append(tail)
            yield TextDelta(tail)

        tool_calls: list[ToolCall] = []
        for i, slot in sorted(calls.items()):
            parsed: Any
            try:
                parsed = json.loads(slot["args"]) if slot["args"].strip() else {}
            except json.JSONDecodeError:
                parsed = None
            tool_calls.append(
                ToolCall(
                    id=slot["id"] or f"call_{i}",
                    name=slot["name"],
                    input=parsed if isinstance(parsed, dict) else None,
                    raw_arguments=slot["args"],
                )
            )
        stop: Any = _FINISH.get(finish or "", "other")
        if finish == "content_filter":
            stop = "refusal"
        if tool_calls and stop != "max_tokens":
            stop = "tool_use"
        yield TurnComplete(
            text="".join(text).strip(),
            tool_calls=tool_calls,
            stop_reason=stop,
            provider_state=None,
            model=self.model,
            refusal_detail="The provider's content filter blocked this reply."
            if stop == "refusal"
            else None,
        )

    def _status_error(self, status: int, detail: str) -> ProviderError:
        logger.error("openai-compatible error %s: %s", status, detail)
        reason = _provider_message(detail)
        if status in (401, 403):
            return ProviderError(
                "The AI provider rejected the API key. Check the key in Settings → AI model."
                + (f" ({reason})" if reason else ""),
                code="ai_auth_failed",
            )
        if status == 404:
            return ProviderError(
                f"Model {self.model} was not found at {self.base_url}. Check the model name."
                + (f" ({reason})" if reason else ""),
                code="ai_model_not_found",
            )
        if status == 429:
            return ProviderError(
                "The AI provider is rate limiting requests. Try again in a minute."
                + (f" ({reason})" if reason else ""),
                code="ai_rate_limited",
            )
        if "reasoning" in reason.lower() and self.reasoning_effort:
            return ProviderError(
                f"This model can't skip thinking. Turn off “Skip thinking” in Settings → AI "
                f"model. ({reason})",
                code="ai_provider_error",
            )
        return ProviderError(
            f"The AI provider returned an error: {reason}"
            if reason
            else "The AI provider returned an error. Try again shortly.",
            code="ai_provider_error",
            retryable=status >= 500,
        )


def _provider_message(detail: str) -> str:
    """The provider's own error text (OpenAI-style {"error": {"message": ...}}), shortened."""
    try:
        data = json.loads(detail)
    except ValueError:
        return ""
    err = data.get("error") if isinstance(data, dict) else None
    msg = err.get("message") if isinstance(err, dict) else err if isinstance(err, str) else None
    return " ".join(str(msg).split())[:200] if msg else ""
