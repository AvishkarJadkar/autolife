"""A scripted LLM provider for tests: replays predefined turns and records what it saw."""

import json
from collections.abc import AsyncIterator, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from app.ai.types import (
    ChatMessage,
    ProviderError,
    StreamEvent,
    TextDelta,
    ToolCall,
    ToolSpec,
    TurnComplete,
)


@dataclass
class Turn:
    text: str = ""
    calls: list[tuple[str, dict[str, Any] | None]] = field(default_factory=list)
    stop_reason: str | None = None


Step = Turn | ProviderError | Callable[[Sequence[ChatMessage]], Turn]


class ScriptedProvider:
    name = "fake"
    model = "fake-model"

    def __init__(self, *steps: Step):
        self.steps = list(steps)
        self.seen: list[list[ChatMessage]] = []
        self.systems: list[str] = []
        self.tool_names: list[list[str]] = []
        self._n = 0

    async def stream_chat(
        self,
        *,
        system: str,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        max_tokens: int | None = None,
    ) -> AsyncIterator[StreamEvent]:
        self.seen.append(list(messages))
        self.systems.append(system)
        self.tool_names.append([t.name for t in tools])
        if not self.steps:
            raise AssertionError("ScriptedProvider ran out of turns")
        step = self.steps.pop(0)
        if isinstance(step, ProviderError):
            raise step
        turn = step(messages) if callable(step) else step
        for word in turn.text.split(" "):
            if word:
                yield TextDelta(word + " ")
        calls = []
        for name, args in turn.calls:
            self._n += 1
            calls.append(
                ToolCall(f"call_{self._n}", name, args, None if args is not None else "{not json")
            )
        yield TurnComplete(
            text=turn.text,
            tool_calls=calls,
            stop_reason=turn.stop_reason or ("tool_use" if calls else "end_turn"),  # type: ignore[arg-type]
            model=self.model,
        )

    def last_tool_results(self) -> list[dict[str, Any]]:
        """Tool results the provider received on its most recent call."""
        msgs = self.seen[-1]
        tool_msgs = [m for m in msgs if m.role == "tool"]
        return (
            [
                {
                    "content": json.loads(r.content) if r.content.startswith("{") else r.content,
                    "is_error": r.is_error,
                }
                for r in tool_msgs[-1].tool_results
            ]
            if tool_msgs
            else []
        )


def parse_sse(body: str) -> list[tuple[str, Any]]:
    events = []
    for chunk in body.strip().split("\n\n"):
        name, data = "message", ""
        for line in chunk.splitlines():
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data += line[6:]
        if data:
            events.append((name, json.loads(data)))
    return events
