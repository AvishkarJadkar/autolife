"""Task management: CRUD, views, search, recurrence and subtasks."""

import uuid
from dataclasses import dataclass
from datetime import date, time, timedelta

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from app.core.errors import AppError, NotFoundError
from app.core.recurrence import next_date_after
from app.core.timeutil import local_now, utcnow
from app.models import Goal, Subtask, Task
from app.models.tasks import PRIORITY_RANK
from app.repositories.base import get_owned_or_404, owned
from app.schemas.tasks import (
    SubtaskCreate,
    SubtaskUpdate,
    TaskCounts,
    TaskCreate,
    TaskOut,
    TaskUpdate,
)
from app.services.context import UserContext, record

OPEN = ("todo", "in_progress")

_priority_rank = case(PRIORITY_RANK, value=Task.priority, else_=0)


@dataclass(frozen=True)
class TaskQuery:
    view: str = "all"
    q: str | None = None
    priority: str | None = None
    tag: str | None = None
    category: str | None = None
    goal_id: uuid.UUID | None = None
    due_from: date | None = None
    due_to: date | None = None
    limit: int = 100
    offset: int = 0


class TaskService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    # ── helpers ────────────────────────────────────────────────
    def _today_and_time(self) -> tuple[date, time]:
        now = local_now(self.ctx.timezone)
        return now.date(), now.time().replace(second=0, microsecond=0)

    def _overdue_clause(self, today: date, now_t: time) -> ColumnElement[bool]:
        return and_(
            Task.status.in_(OPEN),
            or_(
                Task.due_date < today,
                and_(Task.due_date == today, Task.due_time.is_not(None), Task.due_time < now_t),
            ),
        )

    def is_overdue(self, task: Task, today: date | None = None, now_t: time | None = None) -> bool:
        if task.status not in OPEN or task.due_date is None:
            return False
        if today is None or now_t is None:
            today, now_t = self._today_and_time()
        if task.due_date < today:
            return True
        return task.due_date == today and task.due_time is not None and task.due_time < now_t

    def to_out(self, task: Task) -> TaskOut:
        out = TaskOut.model_validate(task)
        out.is_overdue = self.is_overdue(task)
        return out

    async def _check_goal(self, goal_id: uuid.UUID | None) -> None:
        if goal_id is not None:
            await get_owned_or_404(self.db, Goal, goal_id, self.ctx.user_id, "Goal")

    async def get(self, task_id: uuid.UUID) -> Task:
        return await get_owned_or_404(self.db, Task, task_id, self.ctx.user_id, "Task")

    # ── queries ────────────────────────────────────────────────
    async def search(self, query: TaskQuery) -> tuple[list[Task], int]:
        today, now_t = self._today_and_time()
        stmt = owned(Task, self.ctx.user_id)

        if query.view == "today":
            stmt = stmt.where(Task.status.in_(OPEN), Task.due_date <= today)
        elif query.view == "upcoming":
            stmt = stmt.where(Task.status.in_(OPEN), Task.due_date > today)
        elif query.view == "overdue":
            stmt = stmt.where(self._overdue_clause(today, now_t))
        elif query.view == "completed":
            stmt = stmt.where(Task.status == "done")
        else:  # all open tasks
            stmt = stmt.where(Task.status.in_(OPEN))

        if query.q:
            term = query.q.strip()
            stmt = stmt.where(
                or_(
                    Task.search_vector.op("@@")(func.websearch_to_tsquery("simple", term)),
                    Task.title.ilike(f"%{_escape_like(term)}%", escape="\\"),
                )
            )
        if query.priority:
            stmt = stmt.where(Task.priority == query.priority)
        if query.tag:
            stmt = stmt.where(Task.tags.contains([query.tag.lower()]))
        if query.category:
            stmt = stmt.where(Task.category == query.category)
        if query.goal_id:
            stmt = stmt.where(Task.goal_id == query.goal_id)
        if query.due_from:
            stmt = stmt.where(Task.due_date >= query.due_from)
        if query.due_to:
            stmt = stmt.where(Task.due_date <= query.due_to)

        total = (
            await self.db.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()

        if query.view == "completed":
            stmt = stmt.order_by(Task.completed_at.desc().nulls_last())
        else:
            stmt = stmt.order_by(
                Task.due_date.asc().nulls_last(),
                Task.due_time.asc().nulls_last(),
                _priority_rank.desc(),
                Task.created_at.asc(),
            )
        rows = (await self.db.execute(stmt.limit(query.limit).offset(query.offset))).scalars().all()
        return list(rows), total

    async def counts(self) -> TaskCounts:
        today, now_t = self._today_and_time()
        base = owned(Task, self.ctx.user_id).subquery()
        is_open = base.c.status.in_(OPEN)
        overdue = and_(
            is_open,
            or_(
                base.c.due_date < today,
                and_(
                    base.c.due_date == today, base.c.due_time.is_not(None), base.c.due_time < now_t
                ),
            ),
        )
        row = (
            await self.db.execute(
                select(
                    func.count().filter(and_(is_open, base.c.due_date <= today)),
                    func.count().filter(overdue),
                    func.count().filter(and_(is_open, base.c.due_date > today)),
                    func.count().filter(is_open),
                    func.count().filter(base.c.status == "done"),
                )
            )
        ).one()
        return TaskCounts(
            today=row[0], overdue=row[1], upcoming=row[2], all=row[3], completed=row[4]
        )

    async def facets(self) -> tuple[list[str], list[str]]:
        base = owned(Task, self.ctx.user_id).where(Task.status.in_(OPEN)).subquery()
        tags = (
            (
                await self.db.execute(
                    select(func.unnest(base.c.tags).label("tag")).distinct().order_by("tag")
                )
            )
            .scalars()
            .all()
        )
        cats = (
            (
                await self.db.execute(
                    select(base.c.category)
                    .where(base.c.category.is_not(None))
                    .distinct()
                    .order_by(base.c.category)
                )
            )
            .scalars()
            .all()
        )
        return list(tags), list(cats)

    # ── mutations ──────────────────────────────────────────────
    async def create(self, data: TaskCreate) -> Task:
        await self._check_goal(data.goal_id)
        task = Task(
            user_id=self.ctx.user_id,
            title=data.title,
            description=data.description,
            priority=data.priority or "medium",
            status=data.status or "todo",
            due_date=data.due_date,
            due_time=data.due_time,
            category=data.category,
            tags=data.tags or [],
            recurrence_rule=data.recurrence_rule,
            recurrence_anchor=data.due_date if data.recurrence_rule else None,
            goal_id=data.goal_id,
            created_by=self.ctx.actor,
            subtasks=[
                Subtask(user_id=self.ctx.user_id, title=t.strip(), position=i)
                for i, t in enumerate(data.subtasks)
                if t.strip()
            ],
        )
        if task.status == "done":
            task.completed_at = utcnow()
        self.db.add(task)
        await self.db.flush()
        if task.recurrence_rule:
            task.series_id = task.id
        await record(
            self.db,
            self.ctx,
            "task.created",
            entity_type="task",
            entity_id=task.id,
            data={"title": task.title},
        )
        await self.db.refresh(task)
        return task

    async def update(self, task_id: uuid.UUID, data: TaskUpdate) -> Task:
        task = await self.get(task_id)
        changes = data.model_dump(exclude_unset=True)
        for required in ("title", "priority", "status"):
            if required in changes and changes[required] is None:
                changes.pop(required)
        if "tags" in changes and changes["tags"] is None:
            changes["tags"] = []
        if "goal_id" in changes:
            await self._check_goal(changes["goal_id"])

        due_date = changes.get("due_date", task.due_date)
        due_time = changes.get("due_time", task.due_time)
        rule = changes.get("recurrence_rule", task.recurrence_rule)
        if due_time and not due_date:
            raise AppError("A due time needs a due date", code="invalid_due")
        if rule and not due_date:
            raise AppError("Recurring tasks need a due date", code="invalid_recurrence")

        status_change = changes.pop("status", None)
        for key, value in changes.items():
            setattr(task, key, value)
        if "recurrence_rule" in changes:
            if rule:
                task.recurrence_anchor = task.recurrence_anchor or due_date
                task.series_id = task.series_id or task.id
            else:
                task.recurrence_anchor = None
        if status_change and status_change != task.status:
            if status_change == "done":
                await self.db.flush()
                task, _ = await self.complete(task.id)
                return task
            task.status = status_change
            task.completed_at = None
        await self.db.flush()
        await self.db.refresh(task)
        return task

    async def delete(self, task_id: uuid.UUID) -> None:
        task = await self.get(task_id)
        task.deleted_at = utcnow()
        await record(
            self.db,
            self.ctx,
            "task.deleted",
            entity_type="task",
            entity_id=task.id,
            data={"title": task.title},
        )

    async def complete(self, task_id: uuid.UUID) -> tuple[Task, Task | None]:
        """Mark done. For recurring tasks, also creates the next instance (returned)."""
        task = await self.get(task_id)
        if task.status == "done":
            return task, None
        task.status = "done"
        task.completed_at = utcnow()
        next_task: Task | None = None
        if task.recurrence_rule and task.due_date:
            today = local_now(self.ctx.timezone).date()
            after = max(task.due_date, today - timedelta(days=1))
            next_due = next_date_after(
                task.recurrence_rule, task.recurrence_anchor or task.due_date, after
            )
            if next_due is not None:
                next_task = Task(
                    user_id=task.user_id,
                    title=task.title,
                    description=task.description,
                    priority=task.priority,
                    due_date=next_due,
                    due_time=task.due_time,
                    category=task.category,
                    tags=list(task.tags),
                    recurrence_rule=task.recurrence_rule,
                    recurrence_anchor=task.recurrence_anchor or task.due_date,
                    series_id=task.series_id or task.id,
                    goal_id=task.goal_id,
                    created_by=task.created_by,
                    subtasks=[
                        Subtask(user_id=task.user_id, title=s.title, position=s.position)
                        for s in task.subtasks
                    ],
                )
                self.db.add(next_task)
        await self.db.flush()
        await record(
            self.db,
            self.ctx,
            "task.completed",
            entity_type="task",
            entity_id=task.id,
            data={"title": task.title},
        )
        await self.db.refresh(task)
        if next_task is not None:
            await self.db.refresh(next_task)
        return task, next_task

    async def reopen(self, task_id: uuid.UUID) -> Task:
        task = await self.get(task_id)
        if task.status in ("done", "cancelled"):
            task.status = "todo"
            task.completed_at = None
            await self.db.flush()
            await self.db.refresh(task)
        return task

    # ── subtasks ───────────────────────────────────────────────
    async def add_subtask(self, task_id: uuid.UUID, data: SubtaskCreate) -> Task:
        task = await self.get(task_id)
        if len(task.subtasks) >= 100:
            raise AppError("A task can have at most 100 subtasks", code="too_many_subtasks")
        position = max((s.position for s in task.subtasks), default=-1) + 1
        task.subtasks.append(
            Subtask(user_id=self.ctx.user_id, title=data.title.strip(), position=position)
        )
        await self.db.flush()
        await self.db.refresh(task)
        return task

    async def update_subtask(
        self, task_id: uuid.UUID, subtask_id: uuid.UUID, data: SubtaskUpdate
    ) -> Task:
        task = await self.get(task_id)
        sub = next((s for s in task.subtasks if s.id == subtask_id), None)
        if sub is None:
            raise NotFoundError("Subtask not found")
        if data.title is not None:
            sub.title = data.title.strip()
        if data.done is not None:
            sub.completed_at = utcnow() if data.done else None
        await self.db.flush()
        await self.db.refresh(task)
        return task

    async def delete_subtask(self, task_id: uuid.UUID, subtask_id: uuid.UUID) -> Task:
        task = await self.get(task_id)
        sub = next((s for s in task.subtasks if s.id == subtask_id), None)
        if sub is None:
            raise NotFoundError("Subtask not found")
        task.subtasks.remove(sub)
        await self.db.flush()
        await self.db.refresh(task)
        return task


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
