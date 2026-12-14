"""Encryption at rest for third-party credentials (OAuth tokens).

Uses Fernet (AES-128-CBC + HMAC-SHA256). TOKEN_ENCRYPTION_KEY may hold several comma-separated
keys, newest first: new values are encrypted with the first, and any of them can decrypt, so keys
can be rotated without losing connected accounts.
"""

from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import get_settings
from app.core.errors import AppError


class CredentialKeyMissing(AppError):
    status_code = 503
    code = "encryption_not_configured"


@lru_cache
def _fernet(raw: str) -> MultiFernet:
    keys = [k.strip() for k in raw.split(",") if k.strip()]
    try:
        return MultiFernet([Fernet(k.encode()) for k in keys])
    except (ValueError, TypeError) as exc:
        raise CredentialKeyMissing(
            "TOKEN_ENCRYPTION_KEY is not a valid Fernet key (see .env.example)."
        ) from exc


def _cipher() -> MultiFernet:
    key = get_settings().token_encryption_key
    if key is None or not key.get_secret_value().strip():
        raise CredentialKeyMissing(
            "TOKEN_ENCRYPTION_KEY is not set, so account credentials can't be stored securely."
        )
    return _fernet(key.get_secret_value())


def encryption_ready() -> bool:
    try:
        _cipher()
    except CredentialKeyMissing:
        return False
    return True


def encrypt(value: str) -> str:
    return _cipher().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return _cipher().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise CredentialKeyMissing(
            "Stored credentials can't be decrypted with the current TOKEN_ENCRYPTION_KEY. "
            "Reconnect the account."
        ) from exc
