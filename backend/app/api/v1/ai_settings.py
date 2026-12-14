"""Settings → AI model: connect your own model (Ollama, OpenAI, Claude, Gemini, ...)."""

from fastapi import APIRouter

from app.api.deps import DB, Ctx
from app.core.rate_limit import enforce_rate_limit
from app.schemas.ai_settings import AIModelIn, AISettingsOut, AITestOut
from app.services import ai_settings

router = APIRouter(prefix="/me/ai", tags=["ai settings"])


@router.get("", response_model=AISettingsOut)
async def get(db: DB, ctx: Ctx) -> AISettingsOut:
    return await ai_settings.get_settings_out(db, ctx.user_id)


@router.put("", response_model=AISettingsOut)
async def save(body: AIModelIn, db: DB, ctx: Ctx) -> AISettingsOut:
    await enforce_rate_limit(f"ai_settings:{ctx.user_id}", 30, 600)
    return await ai_settings.save(db, ctx, body)


@router.delete("", response_model=AISettingsOut)
async def remove(db: DB, ctx: Ctx) -> AISettingsOut:
    """Stop using your own model and go back to AutoLife's (if the server has one)."""
    return await ai_settings.remove(db, ctx)


@router.post("/test", response_model=AITestOut)
async def test(body: AIModelIn, db: DB, ctx: Ctx) -> AITestOut:
    """Sends a tiny prompt with these settings (saved or not) and reports the result."""
    await enforce_rate_limit(f"ai_test:{ctx.user_id}", 10, 600)
    return await ai_settings.test(db, ctx, body)
