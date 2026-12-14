"""Asking the user's AI model for structured answers inside workflow steps."""

import json
import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.types import ChatMessage, ProviderNotConfigured, ToolSpec, TurnComplete
from app.automation.base import AutomationError
from app.services.ai_settings import get_user_provider, status_for


async def ai_available(db: AsyncSession, user_id: uuid.UUID) -> bool:
    return (await status_for(db, user_id)).configured


def _json_from_text(text: str) -> dict[str, Any] | None:
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = [fenced.group(1)] if fenced else []
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for c in candidates:
        try:
            value = json.loads(c)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None


async def ask_structured(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    system: str,
    prompt: str,
    name: str,
    description: str,
    schema: dict[str, Any],
    max_tokens: int = 4000,
) -> dict[str, Any]:
    """One model turn whose answer is a JSON object matching `schema`.

    The model is offered a single tool whose input is the answer (providers validate tool input
    as JSON); a reply in plain text containing JSON is accepted as a fallback.
    """
    try:
        provider = await get_user_provider(db, user_id)
    except ProviderNotConfigured as exc:
        raise AutomationError(exc.message, code="ai_not_configured") from exc
    tool = ToolSpec(name=name, description=description, input_schema=schema)
    final: TurnComplete | None = None
    async for event in provider.stream_chat(
        system=system + f"\n\nAnswer by calling the `{name}` tool exactly once.",
        messages=[ChatMessage(role="user", text=prompt)],
        tools=[tool],
        max_tokens=max_tokens,
    ):
        if isinstance(event, TurnComplete):
            final = event
    if final is None:
        raise AutomationError("The AI model returned no answer.")
    for call in final.tool_calls:
        if call.name == name and isinstance(call.input, dict):
            return call.input
    parsed = _json_from_text(final.text or "")
    if parsed is None:
        raise AutomationError("The AI model's answer couldn't be read. Try running it again.")
    return parsed
