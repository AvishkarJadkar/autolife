"""Provider-neutral conversation and streaming types.

Conversations are persisted in this neutral shape so the provider can change without
rewriting history. Each adapter translates to and from its own wire format. An adapter
may also attach `provider_state` (its raw response content) to an assistant turn; the
same adapter replays it verbatim on later turns, which keeps the history append-only
(Claude's thinking blocks are only valid when replayed unchanged).
"""

from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["user", "assistant", "tool", "event"]
StopReason = Literal["end_turn", "tool_use", "max_tokens", "refusal", "other"]


@dataclass
class ToolCall:
    id: str
    name: str
    # None when the model produced arguments that are not a JSON object.
    input: dict[str, Any] | None
    raw_arguments: str | None = None


@dataclass
class ToolResult:
    tool_use_id: str
    content: str
    is_error: bool = False


@dataclass
class ChatMessage:
    """One persisted turn.

    user:      text (+ an app-generated `context` block, sent before the text)
    assistant: text + tool_calls (+ provider_state for exact replay)
    tool:      tool_results answering the previous assistant turn's tool_calls
    event:     app-generated note (e.g. "the user approved X"), sent to the model as user text
    """

    role: Role
    text: str = ""
    context: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    provider_state: dict[str, Any] | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]


# ── stream events ────────────────────────────────────────────────


@dataclass
class TextDelta:
    text: str


@dataclass
class TurnComplete:
    text: str
    tool_calls: list[ToolCall]
    stop_reason: StopReason
    provider_state: dict[str, Any] | None = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    refusal_detail: str | None = None


StreamEvent = TextDelta | TurnComplete


class ProviderError(Exception):
    """A model call failed. `message` is safe to show to the user."""

    def __init__(self, message: str, *, code: str = "ai_provider_error", retryable: bool = False):
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable


class ProviderNotConfigured(ProviderError):
    def __init__(self, message: str = "No AI model is connected."):
        super().__init__(message, code="ai_not_configured")
