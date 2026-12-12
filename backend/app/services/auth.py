"""Authentication: signup, login, sessions, password changes."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AuthenticationError, ConflictError, NotFoundError
from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    verify_password,
)
from app.models import Session, User
from app.repositories.activity import ActivityRepository
from app.repositories.sessions import SessionRepository
from app.repositories.users import UserRepository

logger = logging.getLogger(__name__)

# How often last_seen_at / expiry are refreshed for an active session.
_TOUCH_INTERVAL = timedelta(minutes=5)


@dataclass(frozen=True)
class ClientInfo:
    ip_address: str | None
    user_agent: str | None


@dataclass(frozen=True)
class IssuedSession:
    session: Session
    token: str  # raw token: goes into the cookie, never persisted


def _now() -> datetime:
    return datetime.now(UTC)


class AuthService:
    def __init__(self, db: AsyncSession, settings: Settings):
        self.db = db
        self.settings = settings
        self.users = UserRepository(db)
        self.sessions = SessionRepository(db)
        self.activity = ActivityRepository(db)

    # ── signup / login ───────────────────────────────────────────
    async def signup(
        self, *, email: str, password: str, display_name: str, timezone: str, client: ClientInfo
    ) -> tuple[User, IssuedSession]:
        email = email.strip().lower()
        if await self.users.get_by_email(email):
            raise ConflictError("An account with this email already exists", code="email_taken")
        try:
            async with self.db.begin_nested():
                user = await self.users.create(
                    email=email,
                    password_hash=hash_password(password),
                    display_name=display_name,
                    timezone=timezone,
                )
        except IntegrityError as exc:  # concurrent signup with same email
            raise ConflictError(
                "An account with this email already exists", code="email_taken"
            ) from exc
        issued = await self._issue_session(user, client)
        await self.activity.add(user_id=user.id, action="auth.signup", ip_address=client.ip_address)
        logger.info("user signed up user_id=%s", user.id)
        return user, issued

    async def login(
        self, *, email: str, password: str, client: ClientInfo
    ) -> tuple[User, IssuedSession]:
        user = await self.users.get_by_email(email.strip().lower())
        # verify_password runs even for unknown users to keep timing uniform.
        valid = verify_password(password, user.password_hash if user else None)
        if not user or not valid or not user.is_active:
            if user:
                await self.activity.add(
                    user_id=user.id, action="auth.login_failed", ip_address=client.ip_address
                )
                # The request transaction rolls back on error; persist the audit entry first.
                await self.db.commit()
            raise AuthenticationError("Incorrect email or password", code="invalid_credentials")
        if user.password_hash and password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = _now()
        issued = await self._issue_session(user, client)
        await self.activity.add(user_id=user.id, action="auth.login", ip_address=client.ip_address)
        return user, issued

    async def logout(self, session: Session) -> None:
        await self.sessions.revoke(session.user_id, session.id, _now())
        await self.activity.add(user_id=session.user_id, action="auth.logout")

    # ── session resolution ──────────────────────────────────────
    async def resolve(self, token: str) -> tuple[User, Session] | None:
        now = _now()
        session = await self.sessions.get_active_by_hash(
            hash_token(token, self.settings.secret_key), now
        )
        if session is None:
            return None
        user = await self.users.get(session.user_id)
        if user is None or not user.is_active:
            return None
        if now - session.last_seen_at > _TOUCH_INTERVAL:
            session.last_seen_at = now
            session.expires_at = now + timedelta(days=self.settings.session_ttl_days)
        return user, session

    async def _issue_session(self, user: User, client: ClientInfo) -> IssuedSession:
        token = new_token()
        now = _now()
        session = await self.sessions.create(
            user_id=user.id,
            token_hash=hash_token(token, self.settings.secret_key),
            expires_at=now + timedelta(days=self.settings.session_ttl_days),
            last_seen_at=now,
            ip_address=client.ip_address,
            user_agent=(client.user_agent or "")[:512] or None,
        )
        return IssuedSession(session=session, token=token)

    # ── account security ────────────────────────────────────────
    async def change_password(
        self, user: User, current: Session, *, current_password: str, new_password: str
    ) -> int:
        if not verify_password(current_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect", code="invalid_password")
        user.password_hash = hash_password(new_password)
        revoked = await self.sessions.revoke_all_except(user.id, current.id, _now())
        await self.activity.add(
            user_id=user.id, action="auth.password_changed", data={"sessions_revoked": revoked}
        )
        return revoked

    async def list_sessions(self, user_id: uuid.UUID) -> list[Session]:
        return await self.sessions.list_active(user_id, _now())

    async def revoke_session(self, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
        if not await self.sessions.revoke(user_id, session_id, _now()):
            raise NotFoundError("Session not found")
        await self.activity.add(
            user_id=user_id,
            action="auth.session_revoked",
            entity_type="session",
            entity_id=session_id,
        )

    async def revoke_other_sessions(self, user_id: uuid.UUID, keep: uuid.UUID) -> int:
        count = await self.sessions.revoke_all_except(user_id, keep, _now())
        await self.activity.add(
            user_id=user_id, action="auth.other_sessions_revoked", data={"count": count}
        )
        return count
