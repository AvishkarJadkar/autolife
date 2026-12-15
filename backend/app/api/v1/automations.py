"""Automations: built-in workflows (weekly review, daily planning, email follow-up) and runs."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DB, Ctx
from app.core.rate_limit import enforce_rate_limit
from app.schemas.automation import (
    AnswersIn,
    RunBrief,
    RunInput,
    RunOut,
    WorkerStatusOut,
    WorkflowKind,
    WorkflowOut,
    WorkflowUpdate,
)
from app.services import worker_status
from app.services.automation import AutomationService

router = APIRouter(prefix="/automations", tags=["automations"])


@router.get("", response_model=list[WorkflowOut])
async def list_workflows(db: DB, ctx: Ctx) -> list[WorkflowOut]:
    return await AutomationService(db, ctx).list_workflows()


@router.get("/worker", response_model=WorkerStatusOut)
async def worker(_ctx: Ctx) -> WorkerStatusOut:
    """Whether a background worker is running. Without one, queued runs wait."""
    seen = await worker_status.last_seen()
    return WorkerStatusOut(running=seen is not None, last_seen=seen)


@router.patch("/{kind}", response_model=WorkflowOut)
async def update_workflow(
    kind: WorkflowKind, body: WorkflowUpdate, db: DB, ctx: Ctx
) -> WorkflowOut:
    """Turn the schedule on or off, or change its days and time (in the user's timezone)."""
    return await AutomationService(db, ctx).update(kind, body)


@router.post("/{kind}/run", response_model=RunOut, status_code=202)
async def run_now(kind: WorkflowKind, db: DB, ctx: Ctx, body: RunInput | None = None) -> RunOut:
    """Queue a run now (goal planning takes `{"goal_id"}`). The worker executes it; poll
    GET /automations/runs/{id} for progress."""
    await enforce_rate_limit(f"automation_run:{ctx.user_id}", 20, 3600)
    return await AutomationService(db, ctx).run_now(kind, body)


@router.get("/runs", response_model=list[RunBrief])
async def list_runs(
    db: DB,
    ctx: Ctx,
    kind: WorkflowKind | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[RunBrief]:
    return await AutomationService(db, ctx).list_runs(kind, limit)


@router.get("/runs/{run_id}", response_model=RunOut)
async def get_run(run_id: uuid.UUID, db: DB, ctx: Ctx) -> RunOut:
    return await AutomationService(db, ctx).get_run(run_id)


@router.post("/runs/{run_id}/answer", response_model=RunOut)
async def answer_questions(run_id: uuid.UUID, body: AnswersIn, db: DB, ctx: Ctx) -> RunOut:
    """Answer the questions a waiting run asked (or skip them); the run then continues."""
    return await AutomationService(db, ctx).answer(run_id, body)


@router.post("/runs/{run_id}/cancel", response_model=RunOut)
async def cancel_run(run_id: uuid.UUID, db: DB, ctx: Ctx) -> RunOut:
    """Stop a run. Its proposals still waiting for approval are withdrawn."""
    return await AutomationService(db, ctx).cancel(run_id)
