from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

GoogleFeature = Literal["gmail", "calendar"]


class GoogleAccountOut(BaseModel):
    email: str
    features: list[GoogleFeature]
    status: Literal["active", "reauth_required"]
    last_error: str | None
    connected_at: datetime
    calendar_synced_at: datetime | None
    calendar_sync_error: str | None
    # False for accounts connected before Autolife asked for gmail.modify: reconnect to sync
    # read/unread with Gmail.
    gmail_read_sync: bool


class GoogleIntegrationOut(BaseModel):
    # Server has an OAuth client and an encryption key; otherwise the UI shows "requires setup".
    configured: bool
    # For people using the app: why Google can't be connected yet, in plain words.
    setup_message: str | None
    # For whoever runs the server: which settings are missing.
    setup_detail: str | None
    # What Google sign-in offers on this server (Gmail only when GOOGLE_GMAIL_ENABLED is on).
    features_available: list[GoogleFeature]
    redirect_uri: str
    account: GoogleAccountOut | None


class IntegrationsOut(BaseModel):
    google: GoogleIntegrationOut


class GoogleConnectIn(BaseModel):
    features: Annotated[list[GoogleFeature], Field(min_length=1, max_length=2)]


class GoogleConnectOut(BaseModel):
    authorization_url: str


class DisconnectOut(BaseModel):
    revoked_at_google: bool


class CalendarSyncOut(BaseModel):
    created: int
    updated: int
    removed: int
    skipped: int
    synced_at: datetime
    # True when the last sync was recent enough (max_age) and Google wasn't asked again.
    fresh: bool = False
