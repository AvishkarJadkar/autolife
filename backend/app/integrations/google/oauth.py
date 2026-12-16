"""Google OAuth 2.0 (authorization code + PKCE) for a web server application.

Docs: https://developers.google.com/identity/protocols/oauth2/web-server
"""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.core.timeutil import utcnow
from app.integrations.google.http import GoogleAuthError, GoogleError, google_client

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

BASE_SCOPES = ["openid", "email"]
# Least privilege per feature. Gmail: read mail + send (no delete, no settings).
GMAIL_READONLY = "https://www.googleapis.com/auth/gmail.readonly"
# Read plus label changes. AutoLife uses it only to mark messages read/unread; it never deletes.
GMAIL_MODIFY = "https://www.googleapis.com/auth/gmail.modify"
GMAIL_SEND = "https://www.googleapis.com/auth/gmail.send"
FEATURE_SCOPES: dict[str, list[str]] = {
    "gmail": [GMAIL_MODIFY, GMAIL_SEND],
    "calendar": ["https://www.googleapis.com/auth/calendar.events"],
}
FEATURES = tuple(FEATURE_SCOPES)


def available_features() -> tuple[str, ...]:
    """Features this server offers through Google sign-in (Gmail only when enabled)."""
    gmail = get_settings().google_gmail_enabled
    return tuple(f for f in FEATURES if f != "gmail" or gmail)


def scopes_for(features: list[str]) -> list[str]:
    out = list(BASE_SCOPES)
    for f in features:
        out += FEATURE_SCOPES[f]
    return out


def features_granted(scopes: list[str]) -> list[str]:
    """Features whose scopes were all granted (users can untick scopes on Google's screen)."""
    have = set(scopes)
    out = [f for f, needed in FEATURE_SCOPES.items() if set(needed) <= have]
    # Accounts connected before gmail.modify was requested: reading and sending still work,
    # only syncing read/unread to Gmail needs a reconnect.
    if "gmail" not in out and {GMAIL_READONLY, GMAIL_SEND} <= have:
        out.insert(0, "gmail")
    return out


def can_sync_read_state(scopes: list[str]) -> bool:
    return GMAIL_MODIFY in scopes


def new_pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    return verifier, challenge.decode()


def authorization_url(
    *, state: str, features: list[str], code_challenge: str, login_hint: str | None
) -> str:
    s = get_settings()
    params = {
        "client_id": s.google_client_id,
        "redirect_uri": s.resolved_google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes_for(features)),
        "state": state,
        "access_type": "offline",  # refresh token for background sync
        "include_granted_scopes": "true",
        "prompt": "consent",  # always return a refresh token, also on reconnect
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    if login_hint:
        params["login_hint"] = login_hint
    return f"{AUTH_URL}?{urlencode(params)}"


@dataclass
class TokenSet:
    access_token: str
    refresh_token: str | None
    expires_at: datetime
    scopes: list[str]


def _token_set(body: dict) -> TokenSet:
    return TokenSet(
        access_token=body["access_token"],
        refresh_token=body.get("refresh_token"),
        expires_at=utcnow() + timedelta(seconds=int(body.get("expires_in", 3600))),
        scopes=str(body.get("scope", "")).split(),
    )


async def _post_token(data: dict, what: str) -> dict:
    s = get_settings()
    assert s.google_client_secret is not None
    data = {
        **data,
        "client_id": s.google_client_id,
        "client_secret": s.google_client_secret.get_secret_value(),
    }
    try:
        async with google_client() as client:
            resp = await client.post(TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        raise GoogleError("Couldn't reach Google to sign in.") from exc
    if resp.is_success:
        return resp.json()
    try:
        err = resp.json().get("error", "")
    except ValueError:
        err = ""
    if err == "invalid_grant":
        raise GoogleAuthError("Google sign-in expired or was revoked. Reconnect Google.")
    if err in ("invalid_client", "unauthorized_client"):
        raise GoogleError(
            "Google rejected the app's OAuth client. Check GOOGLE_CLIENT_ID and "
            "GOOGLE_CLIENT_SECRET.",
            code="google_client_invalid",
        )
    raise GoogleError(f"Google couldn't {what} (HTTP {resp.status_code}).")


async def exchange_code(code: str, code_verifier: str) -> TokenSet:
    body = await _post_token(
        {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": code_verifier,
            "redirect_uri": get_settings().resolved_google_redirect_uri,
        },
        "finish signing in",
    )
    return _token_set(body)


async def refresh(refresh_token: str) -> TokenSet:
    body = await _post_token(
        {"grant_type": "refresh_token", "refresh_token": refresh_token}, "refresh the sign-in"
    )
    return _token_set(body)


async def userinfo(access_token: str) -> dict:
    try:
        async with google_client() as client:
            resp = await client.get(
                USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}
            )
    except httpx.HTTPError as exc:
        raise GoogleError("Couldn't reach Google to read the account.") from exc
    if not resp.is_success:
        raise GoogleError("Google didn't return the account details.")
    info = resp.json()
    if not info.get("sub") or not info.get("email"):
        raise GoogleError("Google didn't return the account's email address.")
    return info


async def revoke(token: str) -> bool:
    """Best effort: returns False if Google couldn't be told (the local grant is removed anyway)."""
    try:
        async with google_client() as client:
            resp = await client.post(REVOKE_URL, data={"token": token})
    except httpx.HTTPError:
        return False
    # 400 invalid_token means it was already revoked: that's the outcome we wanted.
    return resp.is_success or resp.status_code == 400
