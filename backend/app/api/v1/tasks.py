import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DB, Ctx
from app.schemas.common import OkResponse, Page
from app.schemas.tasks import (
    Priority,
    SubtaskCreate,
    SubtaskUpdate,
    TaskCompleteOut,
    TaskCounts,
    TaskCreate,
    TaskFacets,
    TaskOut,
    TaskUpdate,
    View,
)
from app.services.tasks import TaskQuery, TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskOut])
async def list_tasks(
    db: DB,
    ctx: Ctx,
    view: View = "all",
    q: Annotated[str | None, Query(max_length=200)] = None,
    priority: Priority | None = None,
    tag: Annotated[str | None, Query(max_length=40)] = None,
    category: Annotated[str | None, Query(max_length=40)] = None,
    goal_id: uuid.UUID | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[TaskOut]:
    svc = TaskService(db, ctx)
    items, total = await svc.search(
        TaskQuery(view, q, priority, tag, category, goal_id, due_from, due_to, limit, offset)
    )
    return Page(items=[svc.to_out(t) for t in items], total=total)


@router.get("/counts", response_model=TaskCounts)
async def task_counts(db: DB, ctx: Ctx) -> TaskCounts:
    return await TaskService(db, ctx).counts()


@router.get("/facets", response_model=TaskFacets)
async def task_facets(db: DB, ctx: Ctx) -> TaskFacets:
    tags, categories = await TaskService(db, ctx).facets()
    return TaskFacets(tags=tags, categories=categories)


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(body: TaskCreate, db: DB, ctx: Ctx) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.create(body))


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: uuid.UUID, db: DB, ctx: Ctx) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.get(task_id))


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(task_id: uuid.UUID, body: TaskUpdate, db: DB, ctx: Ctx) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.update(task_id, body))


@router.delete("/{task_id}", response_model=OkResponse)
async def delete_task(task_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await TaskService(db, ctx).delete(task_id)
    return OkResponse()


@router.post("/{task_id}/complete", response_model=TaskCompleteOut)
async def complete_task(task_id: uuid.UUID, db: DB, ctx: Ctx) -> TaskCompleteOut:
    svc = TaskService(db, ctx)
    task, nxt = await svc.complete(task_id)
    return TaskCompleteOut(task=svc.to_out(task), next_task=svc.to_out(nxt) if nxt else None)


@router.post("/{task_id}/reopen", response_model=TaskOut)
async def reopen_task(task_id: uuid.UUID, db: DB, ctx: Ctx) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.reopen(task_id))


@router.post("/{task_id}/subtasks", response_model=TaskOut, status_code=201)
async def add_subtask(task_id: uuid.UUID, body: SubtaskCreate, db: DB, ctx: Ctx) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.add_subtask(task_id, body))


@router.patch("/{task_id}/subtasks/{subtask_id}", response_model=TaskOut)
async def update_subtask(
    task_id: uuid.UUID, subtask_id: uuid.UUID, body: SubtaskUpdate, db: DB, ctx: Ctx
) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.update_subtask(task_id, subtask_id, body))


@router.delete("/{task_id}/subtasks/{subtask_id}", response_model=TaskOut)
async def delete_subtask(task_id: uuid.UUID, subtask_id: uuid.UUID, db: DB, ctx: Ctx) -> TaskOut:
    svc = TaskService(db, ctx)
    return svc.to_out(await svc.delete_subtask(task_id, subtask_id))
