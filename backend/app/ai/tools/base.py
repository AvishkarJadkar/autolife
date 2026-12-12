"""Tool definitions: typed arguments, a risk level and a handler over the service layer.

Handlers receive a UserContext with actor="assistant", so they go through exactly the
same ownership checks and validation as the REST API. A tool can never reach data the
signed-in user could not reach through the UI.
"""

import copy
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.types import ToolSpec
from app.core.timeutil import zone
from app.services.context import UserContext

# read: looks at data · reversible: internal change the user can undo ·
# consequential: deletes data, changes commitments or leaves the app (always approved first)
Risk = Literal["read", "reversible", "consequential"]


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


@dataclass
class ToolEnv:
    db: AsyncSession
    ctx: UserContext
    conversation_id: uuid.UUID | None = None

    def local(self, value: datetime) -> datetime:
        """Interpret a naive datetime as the user's wall-clock time."""
        if value.tzinfo is None:
            return value.replace(tzinfo=zone(self.ctx.timezone))
        return value

    def iso(self, value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.astimezone(zone(self.ctx.timezone)).isoformat(timespec="minutes")


@dataclass
class ToolOutcome:
    summary: str  # one line for the UI chip, e.g. "Created task “Pay rent”"
    data: dict[str, Any]  # JSON returned to the model
    link: str | None = None


@dataclass
class ApprovalPreview:
    title: str
    fields: list[tuple[str, str]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def as_json(self) -> dict[str, Any]:
        return {
            "fields": [{"label": k, "value": v} for k, v in self.fields],
            **self.extra,
        }


Handler = Callable[[ToolEnv, Any], Awaitable[ToolOutcome]]
Check = Callable[[ToolEnv, Any], Awaitable[None]]
Escalate = Callable[[ToolEnv, Any], Awaitable[str | None]]
Preview = Callable[[ToolEnv, Any], Awaitable[ApprovalPreview]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args: type[ToolArgs]
    risk: Risk
    run: Handler
    preview: Preview
    # Raises AppError when the call can't proceed (reported back to the model to fix).
    check: Check | None = None
    # Returns a reason when this particular call needs approval even if the risk level
    # would not (e.g. a new event that overlaps an existing one).
    escalate: Escalate | None = None
    # Reason shown when the tool always needs approval regardless of preferences.
    always_confirm: str | None = None

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, json_schema(self.args))


def json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Self-contained JSON schema: $refs inlined and titles dropped (smaller, portable)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                target = copy.deepcopy(defs[node["$ref"].split("/")[-1]])
                return resolve(target)
            out: dict[str, Any] = {}
            for k, v in node.items():
                if k == "properties" and isinstance(v, dict):
                    # Keys here are field names (a field may be called "title").
                    out[k] = {name: resolve(sub) for name, sub in v.items()}
                elif k != "title":  # schema annotation, not needed by the model
                    out[k] = resolve(v)
            return out
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)
