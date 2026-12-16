import logging
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Query, Request
from fastapi.responses import RedirectResponse

from app.api.deps import DB, AppSettings, Auth, Ctx, get_auth_context
from app.core.crypto import encryption_ready
from app.core.errors import AppError
from app.core.rate_limit import enforce_rate_limit
from app.core.timeutil import utcnow
from app.integrations.google import oauth
from app.integrations.google.oauth import can_sync_read_state
from app.schemas.integrations import (
    CalendarSyncOut,
    DisconnectOut,
    GoogleAccountOut,
    GoogleConnectIn,
    GoogleConnectOut,
    GoogleIntegrationOut,
    IntegrationsOut,
)
from app.services.context import UserContext
from app.services.google_calendar import record_sync_error, sync_google_calendar
from app.services.integrations import (
    complete_google_connect,
    disconnect_google,
    get_google_account,
    start_google_connect,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["integrations"])
SETTINGS_PAGE = "/settings"


@router.get("/integrations", response_model=IntegrationsOut)
async def integrations(db: DB, ctx: Ctx, settings: AppSettings) -> IntegrationsOut:
    account = await get_google_account(db, ctx.user_id)
    detail = None
    if not settings.google_configured:
        detail = "Google OAuth credentials (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET) aren't set."
    elif not encryption_ready():
        detail = "TOKEN_ENCRYPTION_KEY isn't set, so credentials can't be stored securely."
    return IntegrationsOut(
        google=GoogleIntegrationOut(
            configured=detail is None,
            setup_message=(
                "Connecting Google isn't available on this site yet. Everything else works "
                "without it."
                if detail
                else None
            ),
            setup_detail=detail,
            features_available=list(oauth.available_features()),  # type: ignore[arg-type]
            redirect_uri=settings.resolved_google_redirect_uri,
            account=GoogleAccountOut(
                email=account.email,
                features=account.features,  # type: ignore[arg-type]
                status=account.status,  # type: ignore[arg-type]
                last_error=account.last_error,
                connected_at=account.created_at,
                calendar_synced_at=account.calendar_synced_at,
                calendar_sync_error=account.calendar_sync_error,
                gmail_read_sync=can_sync_read_state(account.scopes),
            )
            if account
            else None,
        )
    )


@router.post("/integrations/google/connect", response_model=GoogleConnectOut)
async def google_connect(body: GoogleConnectIn, ctx: Ctx, auth: Auth) -> GoogleConnectOut:
    await enforce_rate_limit(f"google_connect:{ctx.user_id}", 10, 600)
    url = await start_google_connect(ctx, list(dict.fromkeys(body.features)), auth.user.email)
    return GoogleConnectOut(authorization_url=url)


def _back(**params: str) -> RedirectResponse:
    return RedirectResponse(f"{SETTINGS_PAGE}?{urlencode({'tab': 'connections', **params})}")


@router.get("/integrations/google/callback", include_in_schema=False)
async def google_callback(
    request: Request,
    db: DB,
    settings: AppSettings,
    code: Annotated[str | None, Query(max_length=2048)] = None,
    state: Annotated[str | None, Query(max_length=256)] = None,
    error: Annotated[str | None, Query(max_length=200)] = None,
) -> RedirectResponse:
    """Google redirects the browser here. Errors go back to Settings as a readable message."""
    try:
        auth = await get_auth_context(request, db, settings)
    except AppError:
        return RedirectResponse("/login?next=%2Fsettings%3Ftab%3Dconnections")
    if error:
        message = (
            "You cancelled the Google sign-in." if error == "access_denied" else f"Google: {error}"
        )
        return _back(google="error", message=message)
    if not code or not state:
        return _back(google="error", message="Google didn't return a sign-in code.")
    ctx = UserContext(auth.user.id, auth.user.profile.timezone, actor="user")
    try:
        account, missing = await complete_google_connect(db, ctx, code=code, state=state)
    except AppError as exc:
        logger.warning("Google connect failed for %s: %s", ctx.user_id, exc.message)
        return _back(google="error", message=exc.message)
    if "calendar" in account.features:
        try:
            async with db.begin_nested():
                await sync_google_calendar(db, ctx.user_id)
        except AppError as exc:
            logger.warning("initial Google Calendar sync failed: %s", exc.message)
            await record_sync_error(db, ctx.user_id, exc.message)
    params = {"google": "connected"}
    if missing:
        params["missing"] = ",".join(missing)
    return _back(**params)


@router.delete("/integrations/google", response_model=DisconnectOut)
async def google_disconnect(db: DB, ctx: Ctx) -> DisconnectOut:
    return DisconnectOut(revoked_at_google=await disconnect_google(db, ctx))


@router.post("/integrations/google/calendar/sync", response_model=CalendarSyncOut)
async def google_calendar_sync(
    db: DB, ctx: Ctx, max_age: Annotated[int | None, Query(ge=0, le=3600)] = None
) -> CalendarSyncOut:
    """Pull changes from Google now. With max_age (seconds), skip the call to Google if the
    last successful sync is newer than that: the app uses this when the calendar is opened or
    the window regains focus."""
    if max_age is not None:
        account = await get_google_account(db, ctx.user_id)
        synced = account.calendar_synced_at if account else None
        if (
            synced
            and not account.calendar_sync_error
            and utcnow() - synced < timedelta(seconds=max_age)
        ):
            return CalendarSyncOut(
                created=0, updated=0, removed=0, skipped=0, synced_at=synced, fresh=True
            )
    await enforce_rate_limit(f"gcal_sync:{ctx.user_id}", 30, 600)
    return await sync_google_calendar(db, ctx.user_id)
