"""Password hashing and opaque token helpers."""

import base64
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
# Used to equalise timing when the user does not exist.
_DUMMY_HASH = _hasher.hash("timing-equaliser-not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str, secret: str) -> str:
    """Keyed hash of a session token so a DB leak does not leak usable sessions."""
    return hmac.new(secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


# ── Email verification links ─────────────────────────────────────
# Stateless: "<user id>.<expiry>.<signature>", signed with SECRET_KEY over the user id, the
# address being verified and the expiry. Verifying the address marks it verified once; a link
# for an old address or past its expiry is rejected.
EMAIL_TOKEN_TTL_SECONDS = 24 * 3600


def _email_signature(user_id: str, email: str, expires: int, secret: str) -> str:
    msg = f"verify-email:{user_id}:{email.lower()}:{expires}".encode()
    digest = hmac.new(secret.encode(), msg, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def make_email_token(user_id: str, email: str, secret: str, now: float) -> str:
    expires = int(now) + EMAIL_TOKEN_TTL_SECONDS
    return f"{user_id}.{expires}.{_email_signature(user_id, email, expires, secret)}"


def parse_email_token(token: str) -> tuple[str, int, str] | None:
    parts = token.strip().split(".")
    if len(parts) != 3 or not parts[1].isdigit():
        return None
    return parts[0], int(parts[1]), parts[2]


def email_token_valid(
    user_id: str, email: str, expires: int, signature: str, secret: str, now: float
) -> bool:
    if expires < now:
        return False
    return hmac.compare_digest(signature, _email_signature(user_id, email, expires, secret))
