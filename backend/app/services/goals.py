"""Goals with milestones and linked tasks; habits with logs and streaks."""

import uuid
from datetime import date, timedelta

from sqlalchemy import and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, NotFoundError
from app.core.timeutil import local_today, utcnow
from app.models import Goal, Habit, HabitLog, Milestone, Task, UserPreferences
from app.repositories.base import get_owned_or_404, owned
from app.schemas.goals import (
    GoalCreate,
    GoalOut,
    GoalUpdate,
    HabitCreate,
    HabitOut,
    HabitUpdate,
    MilestoneCreate,
    MilestoneUpdate,
)
from app.services.context import UserContext, record
from app.services.streaks import best_daily_streak, daily_streak, week_start, weekly_streak

HISTORY_DAYS = 35


class GoalService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def get(self, goal_id: uuid.UUID) -> Goal:
        return await get_owned_or_404(self.db, Goal, goal_id, self.ctx.user_id, "Goal")

    async def _task_counts(self, goal_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
        if not goal_ids:
            return {}
        rows = await self.db.execute(
            select(
                Task.goal_id,
                func.count(),
                func.count().filter(Task.status == "done"),
            )
            .where(
                Task.user_id == self.ctx.user_id,
                Task.goal_id.in_(goal_ids),
                Task.deleted_at.is_(None),
                Task.status != "cancelled",
            )
            .group_by(Task.goal_id)
        )
        return {gid: (total, done) for gid, total, done in rows.all()}

    def _out(self, goal: Goal, counts: tuple[int, int]) -> GoalOut:
        out = GoalOut.model_validate(goal)
        tasks_total, tasks_done = counts
        ms_total = len(goal.milestones)
        ms_done = sum(1 for m in goal.milestones if m.completed_at)
        out.tasks_total, out.tasks_done = tasks_total, tasks_done
        total = tasks_total + ms_total
        if goal.status == "completed":
            out.progress, out.progress_source = 100, "items" if total else "manual"
        elif total:
            out.progress = round((tasks_done + ms_done) * 100 / total)
            out.progress_source = "items"
        else:
            out.progress, out.progress_source = goal.manual_progress, "manual"
        return out

    async def to_out(self, goals: list[Goal]) -> list[GoalOut]:
        counts = await self._task_counts([g.id for g in goals])
        return [self._out(g, counts.get(g.id, (0, 0))) for g in goals]

    async def search(self, status: str | None) -> list[Goal]:
        stmt = owned(Goal, self.ctx.user_id)
        if status:
            stmt = stmt.where(Goal.status == status)
        stmt = stmt.order_by(Goal.status, Goal.target_date.asc().nulls_last(), Goal.created_at)
        return list((await self.db.execute(stmt)).scalars())

    async def create(self, data: GoalCreate) -> Goal:
        goal = Goal(
            user_id=self.ctx.user_id,
            title=data.title,
            description=data.description,
            category=data.category,
            target_date=data.target_date,
            milestones=[
                Milestone(user_id=self.ctx.user_id, title=m.title, due_date=m.due_date, position=i)
                for i, m in enumerate(data.milestones)
            ],
        )
        self.db.add(goal)
        await self.db.flush()
        await record(
            self.db,
            self.ctx,
            "goal.created",
            entity_type="goal",
            entity_id=goal.id,
            data={"title": goal.title},
        )
        await self.db.refresh(goal)
        return goal

    async def update(self, goal_id: uuid.UUID, data: GoalUpdate) -> Goal:
        goal = await self.get(goal_id)
        changes = data.model_dump(exclude_unset=True)
        for key in ("title", "status", "manual_progress"):
            if key in changes and changes[key] is None:
                changes.pop(key)
        status = changes.pop("status", None)
        for key, value in changes.items():
            setattr(goal, key, value)
        if status and status != goal.status:
            goal.status = status
            goal.completed_at = utcnow() if status == "completed" else None
            await record(
                self.db,
                self.ctx,
                f"goal.{status}",
                entity_type="goal",
                entity_id=goal.id,
                data={"title": goal.title},
            )
        await self.db.flush()
        await self.db.refresh(goal)
        return goal

    async def delete(self, goal_id: uuid.UUID) -> None:
        goal = await self.get(goal_id)
        goal.deleted_at = utcnow()
        # Keep linked tasks and habits, just unlink them.
        await self.db.execute(update(Task).where(Task.goal_id == goal.id).values(goal_id=None))
        await self.db.execute(update(Habit).where(Habit.goal_id == goal.id).values(goal_id=None))
        await record(
            self.db,
            self.ctx,
            "goal.deleted",
            entity_type="goal",
            entity_id=goal.id,
            data={"title": goal.title},
        )

    async def add_milestone(self, goal_id: uuid.UUID, data: MilestoneCreate) -> Goal:
        goal = await self.get(goal_id)
        if len(goal.milestones) >= 50:
            raise AppError("A goal can have at most 50 milestones", code="too_many_milestones")
        pos = max((m.position for m in goal.milestones), default=-1) + 1
        goal.milestones.append(
            Milestone(
                user_id=self.ctx.user_id, title=data.title, due_date=data.due_date, position=pos
            )
        )
        await self.db.flush()
        await self.db.refresh(goal)
        return goal

    async def update_milestone(
        self, goal_id: uuid.UUID, milestone_id: uuid.UUID, data: MilestoneUpdate
    ) -> Goal:
        goal = await self.get(goal_id)
        ms = next((m for m in goal.milestones if m.id == milestone_id), None)
        if ms is None:
            raise NotFoundError("Milestone not found")
        changes = data.model_dump(exclude_unset=True)
        if changes.get("title"):
            ms.title = changes["title"]
        if "due_date" in changes:
            ms.due_date = changes["due_date"]
        if changes.get("done") is not None:
            ms.completed_at = utcnow() if changes["done"] else None
        await self.db.flush()
        await self.db.refresh(goal)
        return goal

    async def delete_milestone(self, goal_id: uuid.UUID, milestone_id: uuid.UUID) -> Goal:
        goal = await self.get(goal_id)
        ms = next((m for m in goal.milestones if m.id == milestone_id), None)
        if ms is None:
            raise NotFoundError("Milestone not found")
        goal.milestones.remove(ms)
        await self.db.flush()
        await self.db.refresh(goal)
        return goal


class HabitService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    async def get(self, habit_id: uuid.UUID) -> Habit:
        return await get_owned_or_404(self.db, Habit, habit_id, self.ctx.user_id, "Habit")

    async def _week_starts_on(self) -> int:
        prefs = await self.db.get(UserPreferences, self.ctx.user_id)
        return prefs.week_starts_on if prefs else 0

    async def to_out(self, habits: list[Habit]) -> list[HabitOut]:
        if not habits:
            return []
        today = local_today(self.ctx.timezone)
        wso = await self._week_starts_on()
        rows = await self.db.execute(
            select(HabitLog.habit_id, HabitLog.log_date).where(
                HabitLog.habit_id.in_([h.id for h in habits]),
                HabitLog.log_date >= today - timedelta(days=400),
            )
        )
        logs: dict[uuid.UUID, set[date]] = {}
        for hid, d in rows.all():
            logs.setdefault(hid, set()).add(d)
        cutoff = today - timedelta(days=HISTORY_DAYS - 1)
        out = []
        for h in habits:
            done = logs.get(h.id, set())
            o = HabitOut.model_validate(h)
            o.done_today = today in done
            o.history = sorted(d for d in done if d >= cutoff)
            if h.frequency == "weekly":
                o.streak = weekly_streak(done, today, h.target_per_period, wso)
                ws = week_start(today, wso)
                o.period_count = sum(1 for d in done if ws <= d <= today)
                o.best_streak = o.streak
            else:
                o.streak = daily_streak(done, today)
                o.period_count = int(o.done_today)
                o.best_streak = best_daily_streak(done)
            out.append(o)
        return out

    async def search(self, include_archived: bool) -> list[Habit]:
        stmt = owned(Habit, self.ctx.user_id)
        if not include_archived:
            stmt = stmt.where(Habit.archived_at.is_(None))
        return list((await self.db.execute(stmt.order_by(Habit.created_at))).scalars())

    async def _check_goal(self, goal_id: uuid.UUID | None) -> None:
        if goal_id:
            await get_owned_or_404(self.db, Goal, goal_id, self.ctx.user_id, "Goal")

    async def create(self, data: HabitCreate) -> Habit:
        await self._check_goal(data.goal_id)
        habit = Habit(
            user_id=self.ctx.user_id,
            title=data.title,
            description=data.description,
            frequency=data.frequency,
            target_per_period=data.target_per_period,
            color=data.color or "slate",
            goal_id=data.goal_id,
        )
        self.db.add(habit)
        await self.db.flush()
        await self.db.refresh(habit)
        await record(
            self.db,
            self.ctx,
            "habit.created",
            entity_type="habit",
            entity_id=habit.id,
            data={"title": habit.title},
        )
        return habit

    async def update(self, habit_id: uuid.UUID, data: HabitUpdate) -> Habit:
        habit = await self.get(habit_id)
        changes = data.model_dump(exclude_unset=True)
        for key in ("title", "frequency", "target_per_period", "color"):
            if key in changes and changes[key] is None:
                changes.pop(key)
        if "goal_id" in changes:
            await self._check_goal(changes["goal_id"])
        archived = changes.pop("archived", None)
        for key, value in changes.items():
            setattr(habit, key, value)
        if habit.frequency == "daily":
            habit.target_per_period = 1
        if archived is not None:
            habit.archived_at = utcnow() if archived else None
        await self.db.flush()
        await self.db.refresh(habit)
        return habit

    async def delete(self, habit_id: uuid.UUID) -> None:
        habit = await self.get(habit_id)
        await self.db.delete(habit)
        await record(
            self.db,
            self.ctx,
            "habit.deleted",
            entity_type="habit",
            entity_id=habit.id,
            data={"title": habit.title},
        )

    async def set_log(self, habit_id: uuid.UUID, day: date, done: bool) -> Habit:
        habit = await self.get(habit_id)
        today = local_today(self.ctx.timezone)
        if day > today:
            raise AppError("You can't check off a future day", code="future_log")
        if day < today - timedelta(days=366):
            raise AppError("That day is too far in the past", code="old_log")
        if done:
            # Idempotent and race-safe (double clicks, two tabs).
            await self.db.execute(
                pg_insert(HabitLog)
                .values(id=uuid.uuid4(), user_id=self.ctx.user_id, habit_id=habit.id, log_date=day)
                .on_conflict_do_nothing(constraint="uq_habit_logs_habit_date")
            )
        else:
            await self.db.execute(
                delete(HabitLog).where(
                    and_(HabitLog.habit_id == habit.id, HabitLog.log_date == day)
                )
            )
        await self.db.flush()
        return habit
