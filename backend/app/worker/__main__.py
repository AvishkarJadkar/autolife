"""Background worker: `python -m app.worker` (run with `uv run python -m app.worker`).

Polls for due reminders every POLL_SECONDS and, hourly, deletes conversations past
the user's retention period. Several workers can run at once: rows are
claimed with SKIP LOCKED. Reminders live in Postgres, so nothing is lost if the worker
restarts; late reminders fire once on startup and are marked late.
"""

import asyncio
import logging
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.redis import close_redis, init_redis
from app.db.session import dispose_engine, init_engine, session_scope
from app.services.conversations import purge_expired_conversations
from app.services.realtime import publish
from app.services.reminders import dispatch_due_reminders

logger = logging.getLogger("app.worker")
HOUSEKEEPING_SECONDS = 3600


async def tick() -> int:
    async with session_scope() as db:
        fired = await dispatch_due_reminders(db)
    # Publish only after the transaction committed.
    for user_id, notification in fired:
        await publish(user_id, "notification", notification.model_dump(mode="json"))
    return len(fired)


async def housekeeping() -> None:
    """Hourly: delete conversations past each user's retention period."""
    async with session_scope() as db:
        purged = await purge_expired_conversations(db)
    if purged:
        logger.info("deleted %d conversation(s) past their retention period", purged)


async def run() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_engine(settings.database_url)
    init_redis(settings.redis_url)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:  # Windows: Ctrl+C raises KeyboardInterrupt instead
            pass
    logger.info("worker started (poll every %ss)", settings.worker_poll_seconds)
    last_housekeeping = 0.0
    try:
        while not stop.is_set():
            try:
                await tick()
            except Exception:
                logger.exception("reminder dispatch failed; retrying next tick")
            if loop.time() - last_housekeeping >= HOUSEKEEPING_SECONDS:
                last_housekeeping = loop.time()
                try:
                    await housekeeping()
                except Exception:
                    logger.exception("housekeeping failed; retrying in an hour")
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.worker_poll_seconds)
            except TimeoutError:
                pass
    finally:
        await dispose_engine()
        await close_redis()
        logger.info("worker stopped")


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
