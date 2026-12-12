"""Data for AI planning and reviews: the day's planning context and the weekly review.

These functions only gather real data; the model writes the plan or the report.
"""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import day_bounds_utc, local_today, zone
from app.models import JournalEntry, Reminder, Task, UserProfile
from app.services.calendar import DEFAULT_DAY, CalendarService
from app.services.context import UserContext
from app.services.goals import GoalService, HabitService
from app.services.streaks import week_start
from app.services.tasks import OPEN, TaskQuery, TaskService


def _iso(value: datetime | None, tz: str) -> str | None:
    return value.astimezone(zone(tz)).isoformat(timespec="minutes") if value else None


def task_brief(t: Any) -> dict[str, Any]:
    return {
        "id": str(t.id),
        "title": t.title,
        "status": t.status,
        "priority": t.priority,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "due_time": t.due_time.strftime("%H:%M") if t.due_time else None,
        "tags": list(t.tags or []),
        "is_overdue": getattr(t, "is_overdue", False),
    }


async def planning_context(db: AsyncSession, ctx: UserContext, day: date) -> dict[str, Any]:
    tz = ctx.timezone
    start, end = day_bounds_utc(day, tz)
    cal = CalendarService(db, ctx)
    events = await cal.occurrences(start, end)
    _, _, slots = await cal.free_slots(day, 15)

    profile = await db.get(UserProfile, ctx.user_id)
    work_start = (profile.work_start if profile else None) or DEFAULT_DAY[0]
    work_end = (profile.work_end if profile else None) or DEFAULT_DAY[1]

    tasks_svc = TaskService(db, ctx)
    today = local_today(tz)
    due, _ = await tasks_svc.search(TaskQuery(view="all", due_to=day, limit=60))
    undated = (
        (
            await db.execute(
                select(Task)
                .where(
                    Task.user_id == ctx.user_id,
                    Task.deleted_at.is_(None),
                    Task.status.in_(OPEN),
                    Task.due_date.is_(None),
                    Task.priority.in_(("high", "critical")),
                )
                .order_by(Task.created_at)
                .limit(15)
            )
        )
        .scalars()
        .all()
    )
    upcoming, _ = await tasks_svc.search(
        TaskQuery(view="all", due_from=day + timedelta(days=1), due_to=day + timedelta(days=7))
    )
    reminders = (
        (
            await db.execute(
                select(Reminder)
                .where(
                    Reminder.user_id == ctx.user_id,
                    Reminder.status == "active",
                    Reminder.next_fire_at >= start,
                    Reminder.next_fire_at < end,
                )
                .order_by(Reminder.next_fire_at)
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    habits = await HabitService(db, ctx).to_out(
        await HabitService(db, ctx).search(include_archived=False)
    )
    return {
        "date": day.isoformat(),
        "weekday": day.strftime("%A"),
        "is_today": day == today,
        "timezone": tz,
        "working_hours": {"start": work_start.strftime("%H:%M"), "end": work_end.strftime("%H:%M")},
        "events": [
            {
                "event_id": str(o.event_id),
                "title": o.title,
                "start": _iso(o.start, tz),
                "end": _iso(o.end, tz),
                "all_day": o.all_day,
                "location": o.location,
            }
            for o in events
        ],
        "free_slots": [
            {"start": _iso(s.start, tz), "end": _iso(s.end, tz), "minutes": s.minutes}
            for s in slots
        ],
        "tasks_due_or_overdue": [task_brief(tasks_svc.to_out(t)) for t in due],
        "important_undated_tasks": [task_brief(tasks_svc.to_out(t)) for t in undated],
        "due_in_next_7_days": [task_brief(tasks_svc.to_out(t)) for t in upcoming[:20]],
        "reminders": [{"title": r.title, "at": _iso(r.next_fire_at, tz)} for r in reminders],
        "habits": [
            {"title": h.title, "frequency": h.frequency, "done_today": h.done_today} for h in habits
        ],
    }


async def weekly_review(db: AsyncSession, ctx: UserContext, start: date) -> dict[str, Any]:
    tz = ctx.timezone
    start = week_start(start, 0)
    end_day = start + timedelta(days=7)
    w_start, _ = day_bounds_utc(start, tz)
    w_end, _ = day_bounds_utc(end_day, tz)

    completed = (
        (
            await db.execute(
                select(Task)
                .where(
                    Task.user_id == ctx.user_id,
                    Task.deleted_at.is_(None),
                    Task.status == "done",
                    Task.completed_at >= w_start,
                    Task.completed_at < w_end,
                )
                .order_by(Task.completed_at)
                .limit(100)
            )
        )
        .scalars()
        .all()
    )
    tasks_svc = TaskService(db, ctx)
    overdue, overdue_total = await tasks_svc.search(TaskQuery(view="overdue", limit=30))
    created = (
        await db.execute(
            select(func.count()).where(
                Task.user_id == ctx.user_id,
                Task.created_at >= w_start,
                Task.created_at < w_end,
            )
        )
    ).scalar_one()

    events = await CalendarService(db, ctx).occurrences(w_start, w_end)
    timed = [o for o in events if not o.all_day]
    meeting_minutes = sum(int((o.end - o.start).total_seconds() // 60) for o in timed)

    habit_svc = HabitService(db, ctx)
    habits = await habit_svc.to_out(await habit_svc.search(include_archived=False))
    goal_svc = GoalService(db, ctx)
    goals = await goal_svc.to_out(await goal_svc.search("active"))

    journal = (
        (
            await db.execute(
                select(JournalEntry)
                .where(
                    JournalEntry.user_id == ctx.user_id,
                    JournalEntry.deleted_at.is_(None),
                    JournalEntry.entry_date >= start,
                    JournalEntry.entry_date < end_day,
                )
                .order_by(JournalEntry.entry_date)
            )
        )
        .scalars()
        .all()
    )
    moods = [j.mood for j in journal if j.mood]
    stale_cutoff = datetime.now(UTC) - timedelta(days=14)
    return {
        "week": {"start": start.isoformat(), "end": (end_day - timedelta(days=1)).isoformat()},
        "tasks": {
            "completed": [
                {"title": t.title, "priority": t.priority, "completed": _iso(t.completed_at, tz)}
                for t in completed
            ],
            "completed_count": len(completed),
            "created_count": created,
            "overdue_count": overdue_total,
            "overdue": [task_brief(tasks_svc.to_out(t)) for t in overdue[:15]],
        },
        "calendar": {
            "events": len(events),
            "timed_events": len(timed),
            "hours_in_events": round(meeting_minutes / 60, 1),
            "titles": sorted({o.title for o in events})[:30],
        },
        "habits": [
            {
                "title": h.title,
                "frequency": h.frequency,
                "target_per_period": h.target_per_period,
                "done_this_week": sum(1 for d in h.history if start <= d < end_day),
                "streak": h.streak,
            }
            for h in habits
        ],
        "goals": [
            {
                "title": g.title,
                "progress": g.progress,
                "target_date": g.target_date.isoformat() if g.target_date else None,
                "possibly_neglected": g.created_at < stale_cutoff and g.progress == 0,
            }
            for g in goals
        ],
        "journal": {
            "entries": len(journal),
            "average_mood": round(sum(moods) / len(moods), 1) if moods else None,
            "titles": [j.title for j in journal if j.title][:10],
        },
    }


def combine_local(day: date, hhmm: time, tz: str) -> datetime:
    return datetime.combine(day, hhmm, tzinfo=zone(tz))
