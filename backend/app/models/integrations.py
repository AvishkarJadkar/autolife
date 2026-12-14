"""Connected third-party accounts and their (encrypted) OAuth credentials."""

import uuid
from datetime import datetime

from sqlalchemy import ARRAY, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamps, UserOwned, UUIDPrimaryKey


class ConnectedAccount(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    __tablename__ = "connected_accounts"
    # One account per provider per user (a second Google account replaces the first).
    __table_args__ = (
        Index("uq_connected_accounts_user_provider", "user_id", "provider", unique=True),
    )

    provider: Mapped[str] = mapped_column(String(32), nullable=False)  # google
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)  # Google "sub"
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    # Features the user turned on (gmail, calendar) and the scopes Google actually granted.
    features: Mapped[list[str]] = mapped_column(ARRAY(String(32)), default=list, nullable=False)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String(255)), default=list, nullable=False)
    # active | reauth_required (refresh token revoked or expired)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    calendar_sync_token: Mapped[str | None] = mapped_column(Text)
    calendar_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calendar_sync_error: Mapped[str | None] = mapped_column(Text)

    credential: Mapped["OAuthCredential | None"] = relationship(
        back_populates="account", cascade="all, delete-orphan", uselist=False, lazy="raise"
    )


class OAuthCredential(UUIDPrimaryKey, UserOwned, Timestamps, Base):
    """Tokens are Fernet-encrypted (app.core.crypto) and never leave the backend."""

    __tablename__ = "oauth_credentials"

    account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("connected_accounts.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    access_token_enc: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    account: Mapped[ConnectedAccount] = relationship(back_populates="credential", lazy="raise")
