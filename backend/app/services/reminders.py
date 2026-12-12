"""Reminders: scheduling maths, CRUD, snooze/complete, and the due-reminder dispatcher."""

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.recurrence import next_after
from app.core.timeutil import utcnow
from app.models import CalendarEvent, Notification, Reminder, Task
from app.repositories.base import get_owned_or_404, owned
from app.schemas.reminders import NotificationOut, ReminderCreate, ReminderUpdate, SnoozeRequest
from app.services.context import UserContext, record

logger = logging.getLogger(__name__)

# One-time reminders may be set this far in the past (clock skew, slow submits): they fire at once.
PAST_GRACE = timedelta(minutes=1)


def first_occurrence(r: Reminder, now: datetime) -> datetime | None:
    """Next series occurrence at or after `now`."""
    if r.remind_at >= now:
        return r.remind_at
    if r.recurrence_rule:
        return next_after(
            r.recurrence_rule, r.remind_at, now - timedelta(microseconds=1), r.timezone
        )
    return None


def _recompute_next_fire(r: Reminder, now: datetime) -> None:
    candidates = [t for t in (r.series_next_at, r.snoozed_until) if t is not None]
    if r.snoozed_until is not None and r.snoozed_until <= now:
        r.snoozed_until = None
        candidates = [t for t in (r.series_next_at,) if t is not None]
    r.next_fire_at = min(candidates) if candidates else None


class ReminderService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def get(self, reminder_id: uuid.UUID) -> Reminder:
        return await get_owned_or_404(self.db, Reminder, reminder_id, self.ctx.user_id, "Reminder")

    async def search(self, view: str, limit: int = 100) -> list[Reminder]:
        stmt = owned(Reminder, self.ctx.user_id)
        if view == "upcoming":
            stmt = stmt.where(Reminder.status == "active").order_by(
                Reminder.next_fire_at.asc().nulls_last()
            )
        elif view == "attention":
            stmt = stmt.where(Reminder.status == "fired").order_by(Reminder.last_fired_at.desc())
        elif view == "completed":
            stmt = stmt.where(Reminder.status.in_(("completed", "cancelled"))).order_by(
                Reminder.updated_at.desc()
            )
        else:
            stmt = stmt.order_by(Reminder.created_at.desc())
        return list((await self.db.execute(stmt.limit(limit))).scalars())

    async def create(
        self,
        data: ReminderCreate,
        *,
        event_id: uuid.UUID | None = None,
        timezone: str | None = None,
    ) -> Reminder:
        now = utcnow()
        if data.task_id:
            await get_owned_or_404(self.db, Task, data.task_id, self.ctx.user_id, "Task")
        if not data.recurrence_rule and data.remind_at < now - PAST_GRACE:
            raise AppError("Reminder time is in the past", code="reminder_in_past")
        r = Reminder(
            user_id=self.ctx.user_id,
            title=data.title,
            notes=data.notes,
            category=data.category,
            remind_at=data.remind_at,
            recurrence_rule=data.recurrence_rule,
            timezone=timezone or self.ctx.timezone,
            status="active",
            task_id=data.task_id,
            event_id=event_id,
            created_by=self.ctx.actor,
        )
        r.series_next_at = first_occurrence(r, now) or (
            data.remind_at if not data.recurrence_rule else None
        )
        if r.series_next_at is None:
            raise AppError("This recurrence has no future occurrences", code="reminder_in_past")
        _recompute_next_fire(r, now)
        self.db.add(r)
        await self.db.flush()
        await record(
            self.db,
            self.ctx,
            "reminder.created",
            entity_type="reminder",
            entity_id=r.id,
            data={"title": r.title, "next_fire_at": r.next_fire_at},
        )
        return r

    async def update(self, reminder_id: uuid.UUID, data: ReminderUpdate) -> Reminder:
        r = await self.get(reminder_id)
        changes = data.model_dump(exclude_unset=True)
        if "title" in changes and changes["title"] is None:
            changes.pop("title")
        if "remind_at" in changes and changes["remind_at"] is None:
            changes.pop("remind_at")
        schedule_changed = bool({"remind_at", "recurrence_rule"} & changes.keys())
        if r.event_id and (schedule_changed or "title" in changes):
            raise AppError(
                "This reminder follows its calendar event. Edit the event instead.",
                code="managed_by_event",
            )
        for key, value in changes.items():
            setattr(r, key, value)
        if schedule_changed:
            now = utcnow()
            if not r.recurrence_rule and r.remind_at < now - PAST_GRACE:
                raise AppError("Reminder time is in the past", code="reminder_in_past")
            r.series_next_at = first_occurrence(r, now) or (
                r.remind_at if not r.recurrence_rule else None
            )
            r.snoozed_until = None
            r.status = "active" if r.series_next_at else "fired"
            r.completed_at = None
            _recompute_next_fire(r, now)
        await self.db.flush()
        return r

    async def snooze(self, reminder_id: uuid.UUID, data: SnoozeRequest) -> Reminder:
        r = await self.get(reminder_id)
        if r.status in ("completed", "cancelled"):
            raise AppError("Completed reminders can't be snoozed", code="invalid_state")
        now = utcnow()
        until = data.until or now + timedelta(minutes=data.minutes or 10)
        if until <= now:
            raise AppError("Snooze time must be in the future", code="invalid_snooze")
        r.snoozed_until = until
        r.status = "active"
        _recompute_next_fire(r, now)
        await self.db.flush()
        await record(
            self.db,
            self.ctx,
            "reminder.snoozed",
            entity_type="reminder",
            entity_id=r.id,
            data={"until": until},
        )
        return r

    async def complete(self, reminder_id: uuid.UUID) -> Reminder:
        r = await self.get(reminder_id)
        if r.status != "completed":
            r.status = "completed"
            r.completed_at = utcnow()
            r.next_fire_at = None
            r.snoozed_until = None
            await self.db.flush()
            await record(
                self.db,
                self.ctx,
                "reminder.completed",
                entity_type="reminder",
                entity_id=r.id,
                data={"title": r.title},
            )
        return r

    async def delete(self, reminder_id: uuid.UUID) -> None:
        r = await self.get(reminder_id)
        await self.db.delete(r)
        await record(
            self.db,
            self.ctx,
            "reminder.deleted",
            entity_type="reminder",
            entity_id=r.id,
            data={"title": r.title},
        )


class NotificationService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def search(self, unread_only: bool, limit: int) -> tuple[list[Notification], int]:
        stmt = owned(Notification, self.ctx.user_id)
        if unread_only:
            stmt = stmt.where(Notification.read_at.is_(None))
        rows = (
            (await self.db.execute(stmt.order_by(Notification.created_at.desc()).limit(limit)))
            .scalars()
            .all()
        )
        unread = (
            await self.db.execute(
                select(func.count()).where(
                    Notification.user_id == self.ctx.user_id, Notification.read_at.is_(None)
                )
            )
        ).scalar_one()
        return list(rows), unread

    async def mark_read(self, notification_id: uuid.UUID) -> None:
        n = await get_owned_or_404(
            self.db, Notification, notification_id, self.ctx.user_id, "Notification"
        )
        if n.read_at is None:
            n.read_at = utcnow()

    async def mark_all_read(self) -> int:
        result = await self.db.execute(
            update(Notification)
            .where(Notification.user_id == self.ctx.user_id, Notification.read_at.is_(None))
            .values(read_at=utcnow())
        )
        return result.rowcount


def _advance(r: Reminder, now: datetime) -> None:
    """Move the series past `now` (skipping occurrences missed while the worker was down)."""
    if r.series_next_at is not None and r.series_next_at <= now:
        r.series_next_at = (
            next_after(r.recurrence_rule, r.remind_at, now, r.timezone)
            if r.recurrence_rule
            else None
        )
    _recompute_next_fire(r, now)
    if r.next_fire_at is None:
        r.status = "fired"


async def dispatch_due_reminders(
    db: AsyncSession, now: datetime | None = None, limit: int = 200
) -> list[tuple[uuid.UUID, NotificationOut]]:
    """Fire every active reminder whose next_fire_at has passed.

    Safe to run concurrently from several workers: rows are claimed with
    FOR UPDATE SKIP LOCKED, so each reminder fires exactly once per occurrence.
    The caller commits, then publishes the returned notifications.
    """
    now = now or utcnow()
    stmt = (
        select(Reminder)
        .where(
            Reminder.status == "active",
            Reminder.next_fire_at.is_not(None),
            Reminder.next_fire_at <= now,
        )
        .order_by(Reminder.next_fire_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    due = list((await db.execute(stmt)).scalars())
    event_ids = {r.event_id for r in due if r.event_id}
    events = (
        {
            e.id: e
            for e in (
                await db.execute(select(CalendarEvent).where(CalendarEvent.id.in_(event_ids)))
            ).scalars()
        }
        if event_ids
        else {}
    )
    fired: list[tuple[uuid.UUID, Notification]] = []
    for r in due:
        scheduled_for = r.next_fire_at
        late = scheduled_for is not None and now - scheduled_for > timedelta(minutes=15)
        event = events.get(r.event_id) if r.event_id else None
        if r.event_id and (event is None or event.deleted_at is not None):
            r.status, r.next_fire_at = "cancelled", None
            continue
        suppressed = False
        if event is not None and scheduled_for is not None and r.snoozed_until is None:
            occurrence = scheduled_for + timedelta(minutes=event.remind_minutes_before or 0)
            suppressed = occurrence in set(event.excluded_starts or [])
        if suppressed:
            _advance(r, now)
            continue
        n = Notification(
            user_id=r.user_id,
            type="event" if r.event_id else "reminder",
            title=r.title,
            body=r.notes,
            link=_link(r),
            data={
                "scheduled_for": scheduled_for.isoformat() if scheduled_for else None,
                "late": late,
                "recurring": bool(r.recurrence_rule),
            },
            reminder_id=r.id,
        )
        db.add(n)
        r.last_fired_at = now
        r.fire_count += 1
        _advance(r, now)
        fired.append((r.user_id, n))
    await db.flush()
    if fired:
        logger.info("dispatched %d reminder(s)", len(fired))
    return [(uid, NotificationOut.model_validate(n)) for uid, n in fired]


def _link(r: Reminder) -> str:
    if r.event_id:
        return f"/calendar?event={r.event_id}"
    if r.task_id:
        return f"/tasks?task={r.task_id}"
    return f"/reminders?reminder={r.id}"
