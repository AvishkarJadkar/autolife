"""Profile, preferences, onboarding and account lifecycle."""

import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, AuthenticationError
from app.core.security import verify_password
from app.models import User
from app.repositories.activity import ActivityRepository
from app.repositories.users import UserRepository
from app.schemas.user import PreferencesUpdate, ProfileUpdate, UserOut

logger = logging.getLogger(__name__)

# Fields a client may clear by sending null.
_NULLABLE_PROFILE_FIELDS = {"lifestyle", "work_start", "work_end"}


def serialize_user(user: User, settings: Settings) -> UserOut:
    return UserOut.model_validate(
        {
            "id": user.id,
            "email": user.email,
            "created_at": user.created_at,
            "onboarding_completed_at": user.onboarding_completed_at,
            "has_password": user.password_hash is not None,
            "email_verified": user.email_verified_at is not None,
            "email_delivery_available": settings.smtp_configured,
            "profile": user.profile,
            "preferences": user.preferences,
        }
    )


class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.users = UserRepository(db)
        self.activity = ActivityRepository(db)

    async def update_profile(self, user: User, data: ProfileUpdate) -> User:
        changes = {
            k: v
            for k, v in data.model_dump(exclude_unset=True).items()
            if v is not None or k in _NULLABLE_PROFILE_FIELDS
        }
        profile = user.profile
        start = changes.get("work_start", profile.work_start)
        end = changes.get("work_end", profile.work_end)
        if start and end and start >= end:
            raise AppError("Working hours must end after they start", code="invalid_hours")
        tz_changed = "timezone" in changes and changes["timezone"] != profile.timezone
        for key, value in changes.items():
            setattr(profile, key, value)
        await self.db.flush()
        if tz_changed:
            # Scheduled automations run at local times: move them to the new zone.
            from app.services.automation import AutomationService
            from app.services.context import UserContext

            await AutomationService(
                self.db, UserContext(user.id, profile.timezone)
            ).reschedule_all()
        if changes:
            await self.activity.add(
                user_id=user.id, action="profile.updated", data={"fields": sorted(changes)}
            )
        return user

    async def update_preferences(
        self, user: User, data: PreferencesUpdate, *, email_available: bool
    ) -> User:
        changes = data.model_dump(exclude_unset=True, exclude_none=True)
        if changes.get("notify_email") and not user.preferences.notify_email:
            if not email_available:
                raise AppError(
                    "Email delivery isn't set up on this server", code="email_unavailable"
                )
            if user.email_verified_at is None:
                raise AppError("Verify your email address first", code="email_unverified")
        for key, value in changes.items():
            setattr(user.preferences, key, value)
        await self.db.flush()
        if changes:
            await self.activity.add(
                user_id=user.id, action="preferences.updated", data={"fields": sorted(changes)}
            )
        return user

    async def complete_onboarding(self, user: User) -> User:
        if user.onboarding_completed_at is None:
            user.onboarding_completed_at = datetime.now(UTC)
            await self.db.flush()
            await self.activity.add(user_id=user.id, action="onboarding.completed")
        return user

    async def delete_account(self, user: User, *, password: str, confirm: str) -> None:
        if confirm != "DELETE":
            raise AppError('Type "DELETE" to confirm', code="confirmation_required")
        if not verify_password(password, user.password_hash):
            raise AuthenticationError("Password is incorrect", code="invalid_password")
        user_id = user.id
        from app.services.integrations import forget_google_for_deleted_user

        await forget_google_for_deleted_user(self.db, user_id)
        # FK cascades remove every personal record owned by this user.
        await self.users.delete(user)
        logger.info("account deleted user_id=%s", user_id)
