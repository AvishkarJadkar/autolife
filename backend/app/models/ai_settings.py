"""A user's own AI model ("bring your own model"). Without a row the server's model is used."""

from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Timestamps, UserOwned, UUIDPrimaryKey


class UserAISettings(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "user_ai_settings"
    __table_args__ = (Index("uq_user_ai_settings_user", "user_id", unique=True),)

    # ollama | openai | anthropic | gemini | custom (any OpenAI-compatible API)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    # Only for ollama/custom; the others use their official endpoint.
    base_url: Mapped[str | None] = mapped_column(String(500))
    # Fernet-encrypted (app.core.crypto). Never returned to the browser; only a short hint is.
    api_key_enc: Mapped[str | None] = mapped_column(Text)
    api_key_hint: Mapped[str | None] = mapped_column(String(12))
    # Sends reasoning_effort=none to OpenAI-compatible models (stops long hidden "thinking").
    disable_thinking: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
