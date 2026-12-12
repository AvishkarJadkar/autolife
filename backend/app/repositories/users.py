import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserPreferences, UserProfile


class UserRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.id == user_id, User.deleted_at.is_(None))
        return (await self.db.execute(stmt)).unique().scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email, User.deleted_at.is_(None))
        return (await self.db.execute(stmt)).unique().scalar_one_or_none()

    async def create(
        self, *, email: str, password_hash: str | None, display_name: str, timezone: str
    ) -> User:
        user = User(email=email, password_hash=password_hash)
        user.profile = UserProfile(display_name=display_name, timezone=timezone, focus_areas=[])
        user.preferences = UserPreferences()
        self.db.add(user)
        await self.db.flush()
        return user

    async def delete(self, user: User) -> None:
        await self.db.delete(user)
        await self.db.flush()
