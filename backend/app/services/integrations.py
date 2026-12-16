"""Connecting, using and disconnecting third-party accounts (Google for now).

Tokens are encrypted at rest and only ever decrypted here, right before a Google API call.
The browser never sees them: the OAuth callback lands on the backend, and the frontend only
learns which features are connected.
"""

import json
import logging
import secrets
import uuid
from datetime import timedelta

from redis.exceptions import RedisError
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt, encryption_ready
from app.core.errors import AppError, ConflictError
from app.core.redis import get_redis
from app.core.timeutil import utcnow
from app.db.session import session_scope
from app.integrations.google import oauth
from app.integrations.google.http import GoogleAuthError
from app.models import CalendarEvent, ConnectedAccount, OAuthCredential, Reminder
from app.services.context import UserContext, record

logger = logging.getLogger(__name__)

STATE_TTL_SECONDS = 600
REFRESH_MARGIN = timedelta(seconds=90)
FEATURE_LABELS = {"gmail": "Gmail", "calendar": "Google Calendar"}


class GoogleNotConfigured(AppError):
    status_code = 503
    code = "google_not_configured"


class GoogleNotConnected(AppError):
    status_code = 409
    code = "google_not_connected"


def _state_key(state: str) -> str:
    return f"oauth:google:{state}"


async def get_google_account(db: AsyncSession, user_id: uuid.UUID) -> ConnectedAccount | None:
    return (
        await db.execute(
            select(ConnectedAccount).where(
                ConnectedAccount.user_id == user_id, ConnectedAccount.provider == "google"
            )
        )
    ).scalar_one_or_none()


async def require_google(db: AsyncSession, user_id: uuid.UUID, feature: str) -> ConnectedAccount:
    """The user's Google account with `feature` connected and usable, or a clear error."""
    label = FEATURE_LABELS[feature]
    if feature not in oauth.available_features():
        raise GoogleNotConfigured(f"{label} isn't available on this server.")
    if not get_settings().google_configured:
        raise GoogleNotConfigured(
            f"{label} isn't set up on this server yet (Google OAuth credentials are missing)."
        )
    account = await get_google_account(db, user_id)
    if account is None or feature not in account.features:
        raise GoogleNotConnected(f"{label} isn't connected. Connect it in Settings → Connections.")
    if account.status != "active":
        raise GoogleNotConnected(
            "Your Google sign-in needs to be renewed. Reconnect in Settings → Connections."
            if account.status == "reauth_required"
            else f"{label} is unavailable: {account.last_error or account.status}."
        )
    return account


# ── connect ───────────────────────────────────────────────────────────────────


async def start_google_connect(
    ctx: UserContext, features: list[str], login_hint: str | None
) -> str:
    settings = get_settings()
    if not settings.google_configured:
        raise GoogleNotConfigured(
            "Google isn't set up on this server: GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are "
            "missing (see README → Google integration)."
        )
    if not encryption_ready():
        raise GoogleNotConfigured(
            "TOKEN_ENCRYPTION_KEY isn't set, so Google credentials can't be stored securely."
        )
    if not features:
        raise AppError("Choose at least one feature to connect.", code="no_features")
    unavailable = [f for f in features if f not in oauth.available_features()]
    if unavailable:
        names = " and ".join(FEATURE_LABELS[f] for f in unavailable)
        raise AppError(f"{names} isn't available on this server.", code="feature_unavailable")
    state = secrets.token_urlsafe(32)
    verifier, challenge = oauth.new_pkce()
    payload = {"user_id": str(ctx.user_id), "features": features, "verifier": verifier}
    try:
        await get_redis().set(_state_key(state), json.dumps(payload), ex=STATE_TTL_SECONDS)
    except RedisError as exc:
        logger.error("could not store OAuth state: %s", exc)
        raise AppError("Couldn't start the Google sign-in. Try again.", code="oauth_state") from exc
    return oauth.authorization_url(
        state=state, features=features, code_challenge=challenge, login_hint=login_hint
    )


async def complete_google_connect(
    db: AsyncSession, ctx: UserContext, *, code: str, state: str
) -> tuple[ConnectedAccount, list[str]]:
    """Finish the OAuth dance. Returns the account and any requested features Google withheld."""
    try:
        raw = await get_redis().getdel(_state_key(state))
    except RedisError as exc:
        logger.error("could not read OAuth state: %s", exc)
        raw = None
    if raw is None:
        raise AppError("This Google sign-in link expired. Start again.", code="oauth_state")
    data = json.loads(raw)
    # The state is bound to the user who started the flow (defeats login-CSRF style swaps).
    if data["user_id"] != str(ctx.user_id):
        raise AppError("This Google sign-in was started by someone else.", code="oauth_state")

    tokens = await oauth.exchange_code(code, data["verifier"])
    info = await oauth.userinfo(tokens.access_token)
    requested: list[str] = data["features"]
    account = await get_google_account(db, ctx.user_id)
    previously = set(account.features) if account else set()
    granted = oauth.features_granted(tokens.scopes)
    features = [
        f
        for f in oauth.available_features()
        if f in granted and (f in requested or f in previously)
    ]
    missing = [f for f in requested if f not in granted]
    if not features:
        raise AppError(
            "Google didn't grant the permissions Autolife needs. Try again and allow access.",
            code="google_scopes_denied",
        )

    if account is not None and account.external_id != info["sub"]:
        # A different Google account replaces the old one; its synced copies go with it.
        await _remove_google_events(db, ctx.user_id)
        await db.delete(account)
        await db.flush()
        account = None
    if account is None:
        account = ConnectedAccount(user_id=ctx.user_id, provider="google", external_id=info["sub"])
        db.add(account)
    account.email = info["email"]
    account.features = features
    account.scopes = tokens.scopes
    account.status = "active"
    account.last_error = None
    if "calendar" not in features:
        account.calendar_sync_token = None
    await db.flush()

    cred = (
        await db.execute(select(OAuthCredential).where(OAuthCredential.account_id == account.id))
    ).scalar_one_or_none()
    if cred is None:
        cred = OAuthCredential(user_id=ctx.user_id, account_id=account.id)
        db.add(cred)
    cred.access_token_enc = encrypt(tokens.access_token)
    if tokens.refresh_token:
        cred.refresh_token_enc = encrypt(tokens.refresh_token)
    cred.expires_at = tokens.expires_at
    await db.flush()
    await record(
        db,
        ctx,
        "integration.connected",
        entity_type="connected_account",
        entity_id=account.id,
        data={"provider": "google", "features": features},
    )
    return account, missing


# ── tokens ────────────────────────────────────────────────────────────────────


async def access_token(db: AsyncSession, account: ConnectedAccount) -> str:
    """A valid access token, refreshed if needed. The credential row is locked meanwhile so
    concurrent requests don't refresh twice."""
    cred = (
        await db.execute(
            select(OAuthCredential)
            .where(OAuthCredential.account_id == account.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if cred is None:
        await _mark_reauth(account.id, "No saved Google sign-in.")
        raise GoogleNotConnected("Reconnect Google in Settings → Connections.")
    if cred.expires_at - REFRESH_MARGIN > utcnow():
        return decrypt(cred.access_token_enc)
    if not cred.refresh_token_enc:
        await _mark_reauth(account.id, "Google didn't provide a refresh token.")
        raise GoogleNotConnected(
            "Your Google sign-in expired. Reconnect in Settings → Connections."
        )
    try:
        tokens = await oauth.refresh(decrypt(cred.refresh_token_enc))
    except GoogleAuthError as exc:
        await _mark_reauth(account.id, exc.message)
        raise
    cred.access_token_enc = encrypt(tokens.access_token)
    if tokens.refresh_token:  # Google may rotate it
        cred.refresh_token_enc = encrypt(tokens.refresh_token)
    cred.expires_at = tokens.expires_at
    await db.flush()
    return tokens.access_token


async def _mark_reauth(account_id: uuid.UUID, message: str) -> None:
    """Persist in its own transaction: the caller's transaction is about to roll back."""
    logger.warning("Google account %s needs reconnecting: %s", account_id, message)
    async with session_scope(system=True) as db:
        await db.execute(
            update(ConnectedAccount)
            .where(ConnectedAccount.id == account_id)
            .values(status="reauth_required", last_error=message[:500])
        )


# ── disconnect ────────────────────────────────────────────────────────────────


async def purge_email_cache(account_id: str) -> None:
    """Drop cached Gmail metadata for an account (it would expire within days anyway)."""
    try:
        redis = get_redis()
        keys = [k async for k in redis.scan_iter(match=f"gmail:meta:{account_id}:*", count=500)]
        if keys:
            await redis.delete(*keys)
    except RedisError as exc:
        logger.error("could not purge email cache for account %s: %s", account_id, exc)


async def forget_google_for_deleted_user(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Account deletion: revoke Autolife's access at Google (best effort) and drop cached mail.
    The database rows themselves go with the user's cascade delete."""
    account = await get_google_account(db, user_id)
    if account is None:
        return
    cred = (
        await db.execute(select(OAuthCredential).where(OAuthCredential.account_id == account.id))
    ).scalar_one_or_none()
    if cred is not None:
        try:
            token = decrypt(cred.refresh_token_enc or cred.access_token_enc)
        except AppError:
            token = None
        if token and not await oauth.revoke(token):
            logger.warning("could not revoke Google token for deleted account %s", account.id)
    await purge_email_cache(str(account.id))


async def disconnect_google(db: AsyncSession, ctx: UserContext) -> bool:
    """Revoke at Google (best effort), delete tokens and synced copies. Returns whether Google
    confirmed the revocation."""
    account = await get_google_account(db, ctx.user_id)
    if account is None:
        raise ConflictError("Google isn't connected.", code="google_not_connected")
    cred = (
        await db.execute(select(OAuthCredential).where(OAuthCredential.account_id == account.id))
    ).scalar_one_or_none()
    revoked = False
    if cred is not None:
        try:
            token = decrypt(cred.refresh_token_enc or cred.access_token_enc)
        except AppError:
            token = None
        if token:
            revoked = await oauth.revoke(token)
        if not revoked:
            logger.warning("could not revoke Google token for account %s", account.id)
    removed = await _remove_google_events(db, ctx.user_id)
    await purge_email_cache(str(account.id))
    await db.delete(account)
    await db.flush()
    await record(
        db,
        ctx,
        "integration.disconnected",
        entity_type="connected_account",
        entity_id=account.id,
        data={"provider": "google", "revoked": revoked, "events_removed": removed},
    )
    return revoked


async def _remove_google_events(db: AsyncSession, user_id: uuid.UUID) -> int:
    ids = (
        (
            await db.execute(
                select(CalendarEvent.id).where(
                    CalendarEvent.user_id == user_id, CalendarEvent.source == "google"
                )
            )
        )
        .scalars()
        .all()
    )
    if ids:
        await db.execute(delete(Reminder).where(Reminder.event_id.in_(ids)))
        await db.execute(delete(CalendarEvent).where(CalendarEvent.id.in_(ids)))
    return len(ids)
