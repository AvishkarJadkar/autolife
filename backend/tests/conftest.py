"""Test fixtures: real Postgres + Redis from docker-compose (test database / redis db 15)."""

import os
from collections.abc import AsyncIterator

# Tests never talk to a real model: whatever the developer's .env says, the provider is
# "none" unless a test installs the scripted fake (tests/fake_llm.py).
os.environ["AI_PROVIDER"] = "none"
# Never use real Google credentials from .env in tests (the Google tests use a fake Google).
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["GOOGLE_CLIENT_SECRET"] = ""
os.environ["TOKEN_ENCRYPTION_KEY"] = ""

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

import app.models  # noqa: F401
from app.core import security
from app.core.config import Settings, get_settings
from app.core.redis import close_redis, get_redis, init_redis
from app.db import rls
from app.db.base import Base
from app.db.session import dispose_engine, get_engine, init_engine
from app.main import create_app

PASSWORD = "correct-horse-battery"


# Fast password hashing for tests only (production keeps argon2 defaults).
security._hasher = security.PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
security._DUMMY_HASH = security._hasher.hash("timing-equaliser")


@pytest.fixture(scope="session")
def settings() -> Settings:
    base = get_settings()
    return base.model_copy(
        update={
            "app_env": "test",
            "database_url": base.test_database_url,
            "redis_url": base.test_redis_url,
            "log_level": "WARNING",
            "rate_limit_auth_per_minute": 1000,
        }
    )


@pytest.fixture(scope="session", autouse=True)
async def _resources(settings: Settings) -> AsyncIterator[None]:
    engine = init_engine(settings.database_url)
    init_redis(settings.redis_url)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        # The same row-level security as the migrations: tests run with it on.
        for stmt in rls.all_statements(rls.owned_tables(Base.metadata)):
            await conn.execute(text(stmt))
    yield
    await dispose_engine()
    await close_redis()


@pytest.fixture(autouse=True)
async def _clean_state() -> AsyncIterator[None]:
    yield
    # Every personal table cascades from users; DELETE is much faster than TRUNCATE
    # on tiny tables.
    async with get_engine().begin() as conn:
        await conn.execute(text("DELETE FROM users"))
    await get_redis().flushdb()


@pytest.fixture
def app(settings: Settings):
    application = create_app(settings, manage_resources=False)
    application.dependency_overrides[get_settings] = lambda: settings
    return application


class APIClient(AsyncClient):
    """httpx client that behaves like the browser app: echoes the CSRF cookie in a header."""

    async def request(self, method, url, **kwargs):  # type: ignore[override]
        if method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            if "autolife_csrf" not in self.cookies:
                await super().request("GET", "/api/v1/auth/csrf")
            headers = dict(kwargs.pop("headers", None) or {})
            headers.setdefault("X-CSRF-Token", self.cookies.get("autolife_csrf"))
            kwargs["headers"] = headers
        return await super().request(method, url, **kwargs)


def make_client(app) -> APIClient:
    return APIClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client(app) -> AsyncIterator[APIClient]:
    async with make_client(app) as c:
        yield c


async def signup(client: AsyncClient, email: str = "ada@example.com", **extra):
    body = {"email": email, "password": PASSWORD, "display_name": "Ada", **extra}
    return await client.post("/api/v1/auth/signup", json=body)


@pytest.fixture
async def authed(client: APIClient) -> APIClient:
    r = await signup(client)
    assert r.status_code == 201, r.text
    return client
