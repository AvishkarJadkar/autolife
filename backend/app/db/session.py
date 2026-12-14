"""Async engine / session management."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.db import rls  # also registers the transaction hook that applies the mode

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def init_engine(url: str, *, echo: bool = False) -> AsyncEngine:
    global _engine, _sessionmaker
    _engine = create_async_engine(url, echo=echo, pool_pre_ping=True)
    _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_engine() -> AsyncEngine:
    if _engine is None:
        raise RuntimeError("Database engine not initialised")
    return _engine


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _sessionmaker = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, committed on success.

    It starts with no user, so row-level security shows nothing until the request signs in
    (get_auth_context) or explicitly works as the system (sign-up, sign-in): see app.db.rls.
    """
    if _sessionmaker is None:
        raise RuntimeError("Database engine not initialised")
    async with _sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def session_scope(
    *, user_id: uuid.UUID | None = None, system: bool = False
) -> AsyncIterator[AsyncSession]:
    """Short-lived session outside a request (workers, streaming endpoints).

    Say whose data it works on: `user_id=` (row-level security limits it to that user) or
    `system=True` (cross-user work such as the worker's queue scans). See app.db.rls.
    """
    if _sessionmaker is None:
        raise RuntimeError("Database engine not initialised")
    if (user_id is None) == (not system):
        raise TypeError("session_scope needs exactly one of user_id= or system=True")
    async with _sessionmaker() as session:
        session.info[rls.KEY] = rls.SYSTEM if system else user_id
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
