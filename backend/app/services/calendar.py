"""Calendar events: recurrence expansion, conflicts, free time, linked reminders."""

import uuid
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, delete, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.core.recurrence import last_occurrence, occurrences_between
from app.core.timeutil import local_to_utc, utcnow
from app.models import CalendarEvent, Reminder, Task, UserProfile
from app.repositories.base import get_owned_or_404, owned
from app.schemas.calendar import EventCreate, EventUpdate, FreeSlot, Occurrence, validate_span
from app.schemas.reminders import ReminderCreate
from app.services.context import UserContext, record
from app.services.reminders import ReminderService

MAX_RANGE = timedelta(days=100)
DEFAULT_DAY = (time(9, 0), time(18, 0))


def expand(event: CalendarEvent, start: datetime, end: datetime) -> list[Occurrence]:
    """Occurrences of `event` overlapping [start, end)."""
    duration = event.end_at - event.start_at
    if event.recurrence_rule:
        starts = occurrences_between(
            event.recurrence_rule, event.start_at, start - duration, end, event.timezone
        )
        excluded = set(event.excluded_starts or [])
        starts = [s for s in starts if s not in excluded]
    else:
        starts = [event.start_at]
    return [
        Occurrence(
            event_id=event.id,
            title=event.title,
            location=event.location,
            color=event.color,
            all_day=event.all_day,
            is_recurring=bool(event.recurrence_rule),
            start=s,
            end=s + duration,
        )
        for s in starts
        if s < end and s + duration > start
    ]


class CalendarService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def get(self, event_id: uuid.UUID) -> CalendarEvent:
        return await get_owned_or_404(self.db, CalendarEvent, event_id, self.ctx.user_id, "Event")

    async def occurrences(
        self, start: datetime, end: datetime, *, exclude_event_id: uuid.UUID | None = None
    ) -> list[Occurrence]:
        if end <= start:
            raise AppError("Range end must be after start", code="invalid_range")
        if end - start > MAX_RANGE:
            raise AppError("Range can be at most 100 days", code="invalid_range")
        # Upper bound on event length lets single events use the (user_id, start_at) index.
        stmt = owned(CalendarEvent, self.ctx.user_id).where(
            CalendarEvent.start_at < end,
            or_(
                and_(CalendarEvent.recurrence_rule.is_(None), CalendarEvent.end_at > start),
                and_(
                    CalendarEvent.recurrence_rule.is_not(None),
                    or_(
                        CalendarEvent.recurrence_end_at.is_(None),
                        CalendarEvent.recurrence_end_at > start - timedelta(days=31),
                    ),
                ),
            ),
        )
        if exclude_event_id:
            stmt = stmt.where(CalendarEvent.id != exclude_event_id)
        events = (await self.db.execute(stmt)).scalars().all()
        out = [occ for e in events for occ in expand(e, start, end)]
        return sorted(out, key=lambda o: (o.start, not o.all_day, o.title))

    async def conflicts(
        self, start: datetime, end: datetime, exclude_event_id: uuid.UUID | None = None
    ) -> list[Occurrence]:
        """Timed occurrences overlapping [start, end). All-day events don't block time."""
        found = await self.occurrences(start, end, exclude_event_id=exclude_event_id)
        return [o for o in found if not o.all_day]

    async def free_slots(
        self, day: date, min_minutes: int
    ) -> tuple[datetime, datetime, list[FreeSlot]]:
        profile = await self.db.get(UserProfile, self.ctx.user_id)
        day_start = (profile.work_start if profile else None) or DEFAULT_DAY[0]
        day_end = (profile.work_end if profile else None) or DEFAULT_DAY[1]
        window_start = local_to_utc(day, day_start, self.ctx.timezone)
        window_end = local_to_utc(day, day_end, self.ctx.timezone)
        cursor = max(window_start, _ceil_5min(utcnow()))
        busy = sorted((o.start, o.end) for o in await self.conflicts(window_start, window_end))
        slots: list[FreeSlot] = []
        for b_start, b_end in busy + [(window_end, window_end)]:
            if b_start > cursor:
                gap_end = min(b_start, window_end)
                minutes = int((gap_end - cursor).total_seconds() // 60)
                if minutes >= min_minutes:
                    slots.append(FreeSlot(start=cursor, end=gap_end, minutes=minutes))
            cursor = max(cursor, b_end)
            if cursor >= window_end:
                break
        return window_start, window_end, slots

    # ── mutations ──────────────────────────────────────────────
    async def create(self, data: EventCreate) -> CalendarEvent:
        if data.task_id:
            await get_owned_or_404(self.db, Task, data.task_id, self.ctx.user_id, "Task")
        external: dict = {}
        if data.calendar == "google":
            from app.services.google_calendar import GOOGLE_COLOR, push_create

            created = await push_create(
                self.db,
                self.ctx,
                _google_fields(data.model_dump(), timezone=self.ctx.timezone),
            )
            external = {
                "source": "google",
                "external_id": created["id"],
                "external_etag": created.get("etag"),
            }
            data = data.model_copy(update={"color": data.color or GOOGLE_COLOR})
        event = CalendarEvent(
            user_id=self.ctx.user_id,
            title=data.title,
            description=data.description,
            location=data.location,
            start_at=data.start_at,
            end_at=data.end_at,
            all_day=bool(data.all_day),
            timezone=self.ctx.timezone,
            recurrence_rule=data.recurrence_rule,
            color=data.color or "default",
            remind_minutes_before=data.remind_minutes_before,
            task_id=data.task_id,
            created_by=self.ctx.actor,
            **external,
        )
        event.recurrence_end_at = _series_end(event)
        self.db.add(event)
        await self.db.flush()
        await self._sync_reminder(event)
        await record(
            self.db,
            self.ctx,
            "event.created",
            entity_type="event",
            entity_id=event.id,
            data={"title": event.title, "start_at": event.start_at},
        )
        return event

    async def update(self, event_id: uuid.UUID, data: EventUpdate) -> CalendarEvent:
        event = await self.get(event_id)
        changes = data.model_dump(exclude_unset=True)
        for key in ("title", "start_at", "end_at", "all_day", "color"):
            if key in changes and changes[key] is None:
                changes.pop(key)
        if "task_id" in changes and changes["task_id"]:
            await get_owned_or_404(self.db, Task, changes["task_id"], self.ctx.user_id, "Task")
        start = changes.get("start_at", event.start_at)
        end = changes.get("end_at", event.end_at)
        try:
            validate_span(start, end)
        except ValueError as exc:
            raise AppError(str(exc), code="invalid_times") from exc
        schedule_keys = {"start_at", "end_at", "recurrence_rule", "remind_minutes_before", "title"}
        if event.source == "google" and GOOGLE_KEYS & changes.keys():
            # Google first: the local copy only changes if Google accepted the edit.
            from app.services.google_calendar import push_update

            current = {k: getattr(event, k) for k in GOOGLE_KEYS}
            event.external_etag = await push_update(
                self.db,
                self.ctx,
                event,
                _google_fields({**current, **changes}, timezone=event.timezone),
            )
        for key, value in changes.items():
            setattr(event, key, value)
        if {"start_at", "recurrence_rule"} & changes.keys():
            event.excluded_starts = []  # old exclusions no longer line up with the new series
        event.recurrence_end_at = _series_end(event)
        await self.db.flush()
        if schedule_keys & changes.keys():
            await self._sync_reminder(event)
        await record(
            self.db,
            self.ctx,
            "event.updated",
            entity_type="event",
            entity_id=event.id,
            data={"fields": sorted(changes)},
        )
        return event

    async def delete(self, event_id: uuid.UUID) -> None:
        event = await self.get(event_id)
        if event.source == "google":
            from app.services.google_calendar import push_delete

            await push_delete(self.db, self.ctx, event)
        event.deleted_at = utcnow()
        await self.db.execute(delete(Reminder).where(Reminder.event_id == event.id))
        await record(
            self.db,
            self.ctx,
            "event.deleted",
            entity_type="event",
            entity_id=event.id,
            data={"title": event.title},
        )

    async def exclude_occurrence(
        self, event_id: uuid.UUID, occurrence_start: datetime
    ) -> CalendarEvent:
        event = await self.get(event_id)
        if not event.recurrence_rule:
            raise AppError("Only recurring events have occurrences", code="not_recurring")
        window = expand(event, occurrence_start, occurrence_start + timedelta(seconds=1))
        if not any(o.start == occurrence_start for o in window):
            raise NotFoundError("No occurrence starts at that time")
        if event.source == "google":
            from app.services.google_calendar import push_exclude

            await push_exclude(self.db, self.ctx, event, occurrence_start)
        event.excluded_starts = [*event.excluded_starts, occurrence_start]
        await self.db.flush()
        await record(
            self.db,
            self.ctx,
            "event.occurrence_removed",
            entity_type="event",
            entity_id=event.id,
            data={"occurrence_start": occurrence_start},
        )
        return event

    async def _sync_reminder(self, event: CalendarEvent) -> None:
        """Keep exactly one reminder per event, `remind_minutes_before` ahead of each occurrence."""
        await self.db.execute(delete(Reminder).where(Reminder.event_id == event.id))
        if event.remind_minutes_before is None:
            return
        remind_at = event.start_at - timedelta(minutes=event.remind_minutes_before)
        now = utcnow()
        if not event.recurrence_rule and remind_at <= now:
            return  # nothing left to remind about
        if event.recurrence_end_at and event.recurrence_end_at <= now:
            return
        await ReminderService(self.db, self.ctx).create(
            ReminderCreate(
                title=event.title,
                notes=_reminder_note(event),
                remind_at=remind_at,
                recurrence_rule=event.recurrence_rule,
            ),
            event_id=event.id,
            timezone=event.timezone,
        )


# Fields that live in Google too; colour, reminders and task links are AutoLife-only.
GOOGLE_KEYS = {
    "title", "description", "location", "start_at", "end_at", "all_day", "recurrence_rule",
}  # fmt: skip


def _google_fields(values: dict, *, timezone: str) -> dict:
    return {
        "title": values["title"],
        "description": values.get("description"),
        "location": values.get("location"),
        "start_at": values["start_at"],
        "end_at": values["end_at"],
        "all_day": bool(values.get("all_day")),
        "timezone": timezone,
        "recurrence_rule": values.get("recurrence_rule"),
    }


def _series_end(event: CalendarEvent) -> datetime | None:
    if not event.recurrence_rule:
        return None
    return last_occurrence(event.recurrence_rule, event.start_at, event.timezone)


def _reminder_note(event: CalendarEvent) -> str:
    mins = event.remind_minutes_before or 0
    when = "now" if mins == 0 else f"in {mins} min" if mins < 60 else f"in {mins // 60} h"
    return f"Starts {when}" + (f" · {event.location}" if event.location else "")


def _ceil_5min(dt: datetime) -> datetime:
    dt = dt.replace(second=0, microsecond=0)
    return dt + timedelta(minutes=(-dt.minute) % 5)
