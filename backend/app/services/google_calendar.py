"""Two-way sync between a user's primary Google Calendar and Autolife.

Pull: incremental (Google sync tokens), run by the worker every few minutes, after connecting and
on "Sync now". Google is the source of truth for events that came from it.
Push: edits to a Google event in Autolife go to Google *first*; the local copy changes only if
Google accepted the change, so the two never silently diverge. Changes the assistant proposes to
existing events are approval-gated before they get here (consequential tools).
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import any_, literal, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.recurrence import last_occurrence
from app.core.timeutil import utcnow
from app.integrations.google.calendar import (
    SYNC_WINDOW_PAST,
    GoogleCalendarClient,
    GoogleEvent,
    from_google,
    to_google,
)
from app.integrations.google.http import GoogleError, google_client
from app.models import CalendarEvent, ConnectedAccount, UserProfile
from app.schemas.integrations import CalendarSyncOut
from app.services.context import UserContext, record
from app.services.integrations import access_token, get_google_account, require_google

logger = logging.getLogger(__name__)
GOOGLE_COLOR = "blue"


@dataclass
class _Counts:
    created: int = 0
    updated: int = 0
    removed: int = 0
    skipped: int = 0


async def _client(db: AsyncSession, user_id: uuid.UUID) -> tuple[ConnectedAccount, str]:
    account = await require_google(db, user_id, "calendar")
    return account, await access_token(db, account)


# ── pull ──────────────────────────────────────────────────────────────────────


async def sync_google_calendar(db: AsyncSession, user_id: uuid.UUID) -> CalendarSyncOut:
    account, token = await _client(db, user_id)
    profile = await db.get(UserProfile, user_id)
    ctx = UserContext(user_id, profile.timezone if profile else "UTC", actor="system")
    now = utcnow()
    full = account.calendar_sync_token is None
    async with google_client() as client:
        gcal = GoogleCalendarClient(client, token)
        try:
            result = await gcal.list_changes(account.calendar_sync_token, now)
        except GoogleError as exc:
            if exc.code != "google_gone":
                raise
            logger.info("Google sync token expired for %s; doing a full sync", user_id)
            full = True
            result = await gcal.list_changes(None, now)

    existing = {
        e.external_id: e
        for e in (
            await db.execute(
                select(CalendarEvent).where(
                    CalendarEvent.user_id == user_id, CalendarEvent.source == "google"
                )
            )
        )
        .scalars()
        .all()
    }
    counts = _Counts()
    events = [from_google(item, result.calendar_tz or ctx.timezone) for item in result.items]
    # Series first, so exceptions to them can be applied afterwards.
    series = [e for e in events if not e.recurring_event_id]
    exceptions = [e for e in events if e.recurring_event_id]
    seen: set[str] = set()
    for ev in series:
        seen.add(ev.id)
        await _apply(db, ctx, existing, ev, counts)
    for ev in exceptions:
        seen.add(ev.id)
        master = existing.get(ev.recurring_event_id or "")
        if master is not None and ev.original_start and master.deleted_at is None:
            if ev.original_start not in (master.excluded_starts or []):
                master.excluded_starts = [*master.excluded_starts, ev.original_start]
        if not ev.cancelled:
            await _apply(db, ctx, existing, ev, counts)
        elif (local := existing.get(ev.id)) is not None and local.deleted_at is None:
            local.deleted_at = now
            counts.removed += 1
    if full:
        # A full listing is authoritative: anything we hold that Google didn't list is gone.
        # Google lists only events ending inside the window; older ones are left alone.
        cutoff = now - SYNC_WINDOW_PAST
        for ext_id, local in existing.items():
            if ext_id in seen or local.deleted_at is not None:
                continue
            still_relevant = local.recurrence_rule or local.end_at >= cutoff
            if still_relevant:
                local.deleted_at = now
                counts.removed += 1

    account.calendar_sync_token = result.next_sync_token
    account.calendar_synced_at = now
    account.calendar_sync_error = None
    await db.flush()
    if counts.created or counts.updated or counts.removed:
        await record(
            db,
            ctx,
            "calendar.synced",
            entity_type="connected_account",
            entity_id=account.id,
            data={**counts.__dict__, "full": full},
        )
    return CalendarSyncOut(**counts.__dict__, synced_at=now)


async def _apply(
    db: AsyncSession,
    ctx: UserContext,
    existing: dict[str | None, CalendarEvent],
    ev: GoogleEvent,
    counts: _Counts,
) -> None:
    from app.services.calendar import CalendarService  # circular: calendar pushes through us

    local = existing.get(ev.id)
    if ev.cancelled:
        if local is not None and local.deleted_at is None:
            local.deleted_at = utcnow()
            counts.removed += 1
        return
    if ev.unsupported:
        logger.info("skipping Google event %s (%s)", ev.id, ev.unsupported)
        counts.skipped += 1
        return
    assert ev.start_at is not None and ev.end_at is not None
    created = local is None
    if local is None:
        local = CalendarEvent(
            user_id=ctx.user_id,
            source="google",
            external_id=ev.id,
            color=GOOGLE_COLOR,
            created_by="system",
            excluded_starts=[],
        )
        db.add(local)
        existing[ev.id] = local
    schedule_changed = created or (
        local.start_at != ev.start_at
        or local.end_at != ev.end_at
        or local.recurrence_rule != ev.recurrence_rule
        or local.title != ev.title
    )
    same_series = not created and (
        local.start_at == ev.start_at and local.recurrence_rule == ev.recurrence_rule
    )
    local.title = ev.title
    local.description = ev.description
    local.location = ev.location
    local.start_at = ev.start_at
    local.end_at = ev.end_at
    local.all_day = ev.all_day
    local.timezone = ev.timezone
    local.recurrence_rule = ev.recurrence_rule
    # Keep exclusions added by exception instances while the series itself is unchanged.
    kept = set(local.excluded_starts or []) if same_series else set()
    local.excluded_starts = sorted(kept | set(ev.excluded_starts))
    local.recurrence_end_at = (
        last_occurrence(ev.recurrence_rule, ev.start_at, ev.timezone)
        if ev.recurrence_rule
        else None
    )
    local.external_etag = ev.etag
    revived = local.deleted_at is not None
    local.deleted_at = None
    await db.flush()
    if schedule_changed and local.remind_minutes_before is not None:
        await CalendarService(db, ctx)._sync_reminder(local)
    if created:
        counts.created += 1
    elif schedule_changed or revived:
        counts.updated += 1


async def sync_all_due(db: AsyncSession, older_than: datetime) -> list[uuid.UUID]:
    """Accounts with Calendar connected whose last sync is older than `older_than`."""
    rows = await db.execute(
        select(ConnectedAccount.user_id).where(
            ConnectedAccount.provider == "google",
            ConnectedAccount.status == "active",
            literal("calendar") == any_(ConnectedAccount.features),
            (ConnectedAccount.calendar_synced_at.is_(None))
            | (ConnectedAccount.calendar_synced_at < older_than),
        )
    )
    return list(rows.scalars().all())


async def record_sync_error(db: AsyncSession, user_id: uuid.UUID, message: str) -> None:
    account = await get_google_account(db, user_id)
    if account is not None:
        account.calendar_sync_error = message[:500]
        account.calendar_synced_at = utcnow()  # back off until the next interval


# ── push ──────────────────────────────────────────────────────────────────────


def _body(**fields: Any) -> dict[str, Any]:
    return to_google(**fields)


async def push_create(db: AsyncSession, ctx: UserContext, fields: dict[str, Any]) -> dict[str, Any]:
    """Create at Google; returns Google's event (id, etag)."""
    _, token = await _client(db, ctx.user_id)
    async with google_client() as client:
        return await GoogleCalendarClient(client, token).insert(_body(**fields))


async def push_update(
    db: AsyncSession, ctx: UserContext, event: CalendarEvent, fields: dict[str, Any]
) -> str | None:
    """Send the event's new state to Google. Returns the new etag."""
    _require_external(event)
    _, token = await _client(db, ctx.user_id)
    async with google_client() as client:
        updated = await GoogleCalendarClient(client, token).patch(
            event.external_id or "", _body(**fields)
        )
    return updated.get("etag")


async def push_delete(db: AsyncSession, ctx: UserContext, event: CalendarEvent) -> None:
    _require_external(event)
    _, token = await _client(db, ctx.user_id)
    async with google_client() as client:
        await GoogleCalendarClient(client, token).delete(event.external_id or "")


async def push_exclude(
    db: AsyncSession, ctx: UserContext, event: CalendarEvent, occurrence_start: datetime
) -> None:
    _require_external(event)
    _, token = await _client(db, ctx.user_id)
    async with google_client() as client:
        await GoogleCalendarClient(client, token).cancel_instance(
            event.external_id or "", occurrence_start
        )


def _require_external(event: CalendarEvent) -> None:
    if not event.external_id:
        raise AppError("This event isn't linked to Google Calendar.", code="not_synced")
