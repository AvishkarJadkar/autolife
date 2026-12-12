"""One-shot snapshot of the user's day: dashboard today, AI daily planning from Stage 3."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.timeutil import day_bounds_utc, local_today, utcnow
from app.models import JournalEntry, Reminder
from app.schemas.reminders import ReminderOut
from app.schemas.today import TodayOverview
from app.services.calendar import CalendarService
from app.services.context import UserContext
from app.services.goals import GoalService, HabitService
from app.services.tasks import TaskQuery, TaskService


async def build_today(db: AsyncSession, ctx: UserContext) -> TodayOverview:
    now = utcnow()
    today = local_today(ctx.timezone, now)
    start, end = day_bounds_utc(today, ctx.timezone)

    cal = CalendarService(db, ctx)
    events = await cal.occurrences(start, end)
    _, _, slots = await cal.free_slots(today, 15)

    tasks_svc = TaskService(db, ctx)
    tasks, _ = await tasks_svc.search(TaskQuery(view="today", limit=50))
    counts = await tasks_svc.counts()

    reminders = (
        (
            await db.execute(
                select(Reminder)
                .where(
                    Reminder.user_id == ctx.user_id,
                    Reminder.status == "active",
                    Reminder.next_fire_at.is_not(None),
                    Reminder.next_fire_at < now + timedelta(hours=24),
                )
                .order_by(Reminder.next_fire_at)
                .limit(8)
            )
        )
        .scalars()
        .all()
    )
    attention = (
        await db.execute(
            select(func.count()).where(Reminder.user_id == ctx.user_id, Reminder.status == "fired")
        )
    ).scalar_one()

    habit_svc = HabitService(db, ctx)
    habits = await habit_svc.to_out(await habit_svc.search(include_archived=False))

    goal_svc = GoalService(db, ctx)
    goals = await goal_svc.to_out((await goal_svc.search("active"))[:4])

    journaled = (
        await db.execute(
            select(func.count()).where(
                JournalEntry.user_id == ctx.user_id,
                JournalEntry.deleted_at.is_(None),
                JournalEntry.entry_date == today,
            )
        )
    ).scalar_one() > 0

    return TodayOverview(
        date=today,
        timezone=ctx.timezone,
        generated_at=now,
        events=events,
        tasks=[tasks_svc.to_out(t) for t in tasks],
        task_counts=counts,
        reminders=[ReminderOut.model_validate(r) for r in reminders],
        reminders_needing_attention=attention,
        habits=habits,
        goals=goals,
        free_slots=slots,
        free_minutes=sum(s.minutes for s in slots),
        journaled_today=journaled,
    )
