"""FastAPI application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import CSRFMiddleware, RequestContextMiddleware
from app.core.redis import close_redis, init_redis
from app.db.session import dispose_engine, init_engine
from app.integrations.google.http import close_google_client

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, *, manage_resources: bool = True) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if manage_resources:
            init_engine(settings.database_url)
            init_redis(settings.redis_url)
        logger.info("AI Life OS API started (env=%s)", settings.app_env)
        yield
        if manage_resources:
            await dispose_engine()
            await close_redis()
            await close_google_client()

    app = FastAPI(
        title="AI Life OS API",
        version="0.1.0",
        lifespan=lifespan,
        # Nothing legitimate is bigger (a 100k-character journal entry is ~400 KB); this stops
        # oversized bodies from tying up memory.
        max_body_size=2 * 1024 * 1024,
        docs_url=None if settings.is_production else "/api/docs",
        openapi_url=None if settings.is_production else "/api/openapi.json",
        redoc_url=None,
    )
    # Order: last added runs first. Request context wraps everything.
    app.add_middleware(CSRFMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
