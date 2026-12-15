"""Background worker: `python -m app.worker` (run with `uv run python -m app.worker`).

Polls for due reminders every POLL_SECONDS, pulls Google Calendar changes for connected
accounts every GOOGLE_CALENDAR_SYNC_MINUTES and, hourly, deletes conversations past the
user's retention period. It also runs automations: starts scheduled workflows, executes
queued runs step by step and recovers runs whose worker died. Several workers can run at
once: rows are claimed with SKIP LOCKED. Reminders live in Postgres, so nothing is lost if
the worker restarts; late reminders fire once on startup and are marked late.
"""

import asyncio
import logging
import signal
from datetime import timedelta

from app.automation import engine as automations
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.logging import configure_logging
from app.core.mailer import get_mailer_for
from app.core.redis import close_redis, init_redis
from app.core.timeutil import utcnow
from app.db.session import dispose_engine, init_engine, session_scope
from app.services.conversations import purge_expired_conversations
from app.services.email_notifications import deliver_pending
from app.services.google_calendar import record_sync_error, sync_all_due, sync_google_calendar
from app.services.realtime import publish
from app.services.reminders import dispatch_due_reminders
from app.services.worker_status import beat

logger = logging.getLogger("app.worker")
HOUSEKEEPING_SECONDS = 3600
CALENDAR_CHECK_SECONDS = 30
AUTOMATION_SCHEDULE_SECONDS = 30
AUTOMATION_POLL_SECONDS = 2.0  # queued runs start within ~2 s (cheap indexed query)


async def run_automations(stop: asyncio.Event) -> None:
    """Executes queued automation runs. Separate from the main loop so a slow AI step
    never delays reminders, and manual runs start almost immediately."""
    while not stop.is_set():
        # Tell the API this worker is alive (the Automations page warns when it isn't).
        try:
            await beat()
        except Exception:
            logger.exception("couldn't write the worker heartbeat; retrying shortly")
        try:
            await automations.run_pending()
        except Exception:
            logger.exception("automation runs failed; retrying shortly")
        try:
            await asyncio.wait_for(stop.wait(), timeout=AUTOMATION_POLL_SECONDS)
        except TimeoutError:
            pass


async def tick() -> int:
    async with session_scope(system=True) as db:
        fired = await dispatch_due_reminders(db)
    # Publish only after the transaction committed.
    for user_id, notification in fired:
        await publish(user_id, "notification", notification.model_dump(mode="json"))
    return len(fired)


async def send_emails(settings: Settings) -> int:
    """Email copies of new notifications (see app.services.email_notifications)."""
    async with session_scope(system=True) as db:
        return await deliver_pending(db, settings, get_mailer_for(settings))


async def housekeeping() -> None:
    """Hourly: delete conversations past each user's retention period."""
    async with session_scope(system=True) as db:
        purged = await purge_expired_conversations(db)
    if purged:
        logger.info("deleted %d conversation(s) past their retention period", purged)


async def sync_calendars(every_minutes: int) -> int:
    """Pull Google Calendar changes for accounts not synced in the last `every_minutes`.
    Each account syncs in its own transaction, so one failure doesn't block the others."""
    async with session_scope(system=True) as db:
        due = await sync_all_due(db, utcnow() - timedelta(minutes=every_minutes))
    synced = 0
    for user_id in due:
        try:
            async with session_scope(user_id=user_id) as db:
                await sync_google_calendar(db, user_id)
            synced += 1
        except AppError as exc:
            logger.warning("Google Calendar sync failed for %s: %s", user_id, exc.message)
            async with session_scope(user_id=user_id) as db:
                await record_sync_error(db, user_id, exc.message)
        except Exception:
            logger.exception("Google Calendar sync crashed for %s", user_id)
            async with session_scope(user_id=user_id) as db:
                await record_sync_error(db, user_id, "Sync failed because of an internal error.")
    return synced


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
    if not settings.smtp_configured:
        logger.info("SMTP isn't configured: email notifications are off")
    last_housekeeping = 0.0
    last_calendar = 0.0
    last_schedule = 0.0
    runner = asyncio.create_task(run_automations(stop))
    try:
        while not stop.is_set():
            try:
                await tick()
            except Exception:
                logger.exception("reminder dispatch failed; retrying next tick")
            try:
                await send_emails(settings)
            except Exception:
                logger.exception("email delivery failed; retrying next tick")
            if loop.time() - last_schedule >= AUTOMATION_SCHEDULE_SECONDS:
                last_schedule = loop.time()
                try:
                    await automations.recover()
                    await automations.schedule_due()
                except Exception:
                    logger.exception("automation scheduling failed; retrying shortly")
            if settings.google_configured and (
                loop.time() - last_calendar >= CALENDAR_CHECK_SECONDS
            ):
                last_calendar = loop.time()
                try:
                    await sync_calendars(settings.google_calendar_sync_minutes)
                except Exception:
                    logger.exception("calendar sync round failed; retrying next minute")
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
        stop.set()
        runner.cancel()
        try:
            await runner
        except asyncio.CancelledError:
            pass
        await dispose_engine()
        await close_redis()
        logger.info("worker stopped")


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        pass
