"""Automations for one user: the built-in workflows, their schedules and their runs."""

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.permissions import is_off, off_message
from app.ai.tools.catalog import REGISTRY
from app.automation import engine
from app.automation.base import REGISTRY_WORKFLOWS, Workflow
from app.automation.llm import ai_available
from app.automation.schedule import describe, next_run
from app.core.errors import AppError, ConflictError, NotFoundError
from app.core.timeutil import utcnow
from app.models import ActionApproval, AutomationRun, AutomationWorkflow
from app.schemas.assistant import ApprovalOut
from app.schemas.automation import (
    AnswersIn,
    RunBrief,
    RunInput,
    RunOut,
    RunStepOut,
    ScheduleIn,
    WorkflowOut,
    WorkflowUpdate,
)
from app.services.context import UserContext, record
from app.services.goals import GoalService
from app.services.integrations import require_google

logger = logging.getLogger(__name__)

# How the Automations page lists them: everyday routines first, on-demand planning last.
DISPLAY_ORDER = ["daily_planning", "email_followup", "weekly_review", "goal_planning"]


class AutomationService:
    def __init__(self, db: AsyncSession, ctx: UserContext):
        self.db = db
        self.ctx = ctx

    # ── workflows ──────────────────────────────────────────────────────────────────

    async def _rows(self) -> dict[str, AutomationWorkflow]:
        """The user's workflow rows, creating any missing built-in (off by default)."""
        rows = {
            r.kind: r
            for r in (
                await self.db.execute(
                    select(AutomationWorkflow).where(AutomationWorkflow.user_id == self.ctx.user_id)
                )
            ).scalars()
        }
        missing = [wf for kind, wf in REGISTRY_WORKFLOWS.items() if kind not in rows]
        for wf in missing:
            row = AutomationWorkflow(
                user_id=self.ctx.user_id,
                kind=wf.kind,
                enabled=False,
                schedule=dict(wf.default_schedule),
            )
            self.db.add(row)
            rows[wf.kind] = row
        if missing:
            await self.db.flush()
        return rows

    async def _row(self, kind: str) -> tuple[Workflow, AutomationWorkflow]:
        wf = REGISTRY_WORKFLOWS.get(kind)
        if wf is None:
            raise NotFoundError("Unknown automation")
        return wf, (await self._rows())[kind]

    async def blocked_reason(self, wf: Workflow) -> str | None:
        for name in wf.tools:
            if await is_off(self.db, self.ctx.user_id, name):
                return off_message(REGISTRY[name])
        if "ai" in wf.needs and not await ai_available(self.db, self.ctx.user_id):
            return "Needs an AI model. Connect one in Settings → AI model."
        if "gmail" in wf.needs:
            try:
                await require_google(self.db, self.ctx.user_id, "gmail")
            except AppError as exc:
                return exc.message
        return None

    async def _last_runs(self) -> dict[uuid.UUID, AutomationRun]:
        rows = (
            (
                await self.db.execute(
                    select(AutomationRun)
                    .where(AutomationRun.user_id == self.ctx.user_id)
                    .ext(distinct_on(AutomationRun.workflow_id))
                    .order_by(AutomationRun.workflow_id, AutomationRun.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return {r.workflow_id: r for r in rows}

    async def _out(
        self, wf: Workflow, row: AutomationWorkflow, last: AutomationRun | None
    ) -> WorkflowOut:
        return WorkflowOut(
            kind=wf.kind,  # type: ignore[arg-type]
            name=wf.name,
            description=wf.description,
            steps=[s.title for s in wf.steps],
            needs=list(wf.needs),
            schedulable=wf.schedulable,
            input_key=wf.input_key,
            enabled=row.enabled,
            schedule=ScheduleIn.model_validate(
                row.schedule or wf.default_schedule or {"weekdays": [0], "time": "09:00"}
            ),
            schedule_text=describe(row.schedule),
            next_run_at=row.next_run_at if row.enabled else None,
            last_run=RunBrief.model_validate(last) if last else None,
            blocked_reason=await self.blocked_reason(wf),
        )

    async def list_workflows(self) -> list[WorkflowOut]:
        rows = await self._rows()
        last = await self._last_runs()
        kinds = sorted(REGISTRY_WORKFLOWS, key=lambda k: DISPLAY_ORDER.index(k))
        return [
            await self._out(REGISTRY_WORKFLOWS[k], rows[k], last.get(rows[k].id)) for k in kinds
        ]

    async def update(self, kind: str, body: WorkflowUpdate) -> WorkflowOut:
        wf, row = await self._row(kind)
        if not wf.schedulable and (body.enabled or body.schedule):
            raise AppError(f"{wf.name} runs on demand only.", code="not_schedulable")
        if body.schedule is not None:
            row.schedule = body.schedule.model_dump()
        if body.enabled is not None:
            row.enabled = body.enabled
        row.next_run_at = (
            next_run(row.schedule, self.ctx.timezone, utcnow()) if row.enabled else None
        )
        await record(
            self.db,
            self.ctx,
            "automation.updated",
            entity_type="automation",
            entity_id=row.id,
            data={"kind": kind, "enabled": row.enabled, "schedule": describe(row.schedule)},
        )
        await self.db.flush()
        return await self._out(wf, row, (await self._last_runs()).get(row.id))

    async def reschedule_all(self) -> None:
        """After a timezone change: recompute next run times in the new zone."""
        for row in (await self._rows()).values():
            if row.enabled:
                row.next_run_at = next_run(row.schedule, self.ctx.timezone, utcnow())

    # ── runs ──────────────────────────────────────────────────────────────────────

    async def run_now(self, kind: str, body: RunInput | None = None) -> RunOut:
        wf, row = await self._row(kind)
        reason = await self.blocked_reason(wf)
        if reason:
            raise AppError(reason, code="automation_blocked")
        run_input, title, match = None, None, None
        if wf.input_key == "goal_id":
            if body is None or body.goal_id is None:
                raise AppError("Choose a goal to plan.", code="goal_required")
            goal = await GoalService(self.db, self.ctx).get(body.goal_id)  # 404 if not theirs
            if goal.status != "active":
                raise AppError(f"“{goal.title}” is {goal.status}.", code="goal_not_active")
            run_input = {"goal_id": str(goal.id)}
            title = f"{wf.name}: {goal.title}"
            match = ("goal_id", str(goal.id))
        locked = (
            await self.db.execute(
                select(AutomationWorkflow).where(AutomationWorkflow.id == row.id).with_for_update()
            )
        ).scalar_one()
        if await engine.has_active_run(self.db, locked.id, input_match=match):
            what = "this goal" if match else wf.name
            raise ConflictError(
                f"Planning for {what} is already in progress. Finish or cancel that run first."
                if match
                else f"{wf.name} is already running. Wait for it to finish or cancel it.",
                code="automation_active",
            )
        run = await engine.start_run(self.db, locked, "manual", run_input, title)
        await record(
            self.db,
            self.ctx,
            "automation.run_started",
            entity_type="automation_run",
            entity_id=run.id,
            data={"kind": kind},
        )
        return await self.get_run(run.id)

    async def _get(self, run_id: uuid.UUID, *, lock: bool = False) -> AutomationRun:
        stmt = (
            select(AutomationRun)
            .where(AutomationRun.id == run_id, AutomationRun.user_id == self.ctx.user_id)
            .options(selectinload(AutomationRun.steps))
            .execution_options(populate_existing=True)
        )
        if lock:
            stmt = stmt.with_for_update(of=AutomationRun)
        run = (await self.db.execute(stmt)).scalar_one_or_none()
        if run is None:
            raise NotFoundError("Run not found")
        return run

    async def get_run(self, run_id: uuid.UUID) -> RunOut:
        run = await self._get(run_id)
        approvals = (
            (
                await self.db.execute(
                    select(ActionApproval)
                    .where(
                        ActionApproval.automation_run_id == run.id,
                        ActionApproval.user_id == self.ctx.user_id,
                    )
                    .order_by(ActionApproval.created_at)
                )
            )
            .scalars()
            .all()
        )
        now = utcnow()
        for a in approvals:  # show expiry without waiting for the worker
            if a.status == "pending" and a.expires_at < now:
                a.status = "expired"
        questions: list[str] = []
        if run.waiting_for == "input" and run.current_step < len(run.steps):
            key = run.steps[run.current_step].key
            questions = list(run.state.get(key, {}).get("questions", []))
        return RunOut(
            **RunBrief.model_validate(run).model_dump(),
            report=run.report,
            questions=questions,
            steps=[RunStepOut.model_validate(s) for s in run.steps],
            approvals=[ApprovalOut.model_validate(a) for a in approvals],
        )

    async def list_runs(self, kind: str | None, limit: int) -> list[RunBrief]:
        stmt = select(AutomationRun).where(AutomationRun.user_id == self.ctx.user_id)
        if kind:
            stmt = stmt.where(AutomationRun.kind == kind)
        stmt = stmt.order_by(AutomationRun.created_at.desc()).limit(limit)
        return [RunBrief.model_validate(r) for r in (await self.db.execute(stmt)).scalars()]

    async def answer(self, run_id: uuid.UUID, body: AnswersIn) -> RunOut:
        run = await self._get(run_id, lock=True)
        try:
            await engine.answer_questions(self.db, run, None if body.skip else body.answers)
        except AppError as exc:
            if exc.code == "run_not_waiting":
                raise ConflictError(exc.message, code=exc.code) from exc
            raise
        await record(
            self.db,
            self.ctx,
            "automation.questions_answered" if not body.skip else "automation.questions_skipped",
            entity_type="automation_run",
            entity_id=run.id,
            data={"kind": run.kind},
        )
        await self.db.flush()
        return await self.get_run(run.id)

    async def cancel(self, run_id: uuid.UUID) -> RunOut:
        run = await self._get(run_id, lock=True)
        try:
            await engine.cancel_run(self.db, run)
        except AppError as exc:
            raise ConflictError(exc.message, code="run_not_active") from exc
        await record(
            self.db,
            self.ctx,
            "automation.run_cancelled",
            entity_type="automation_run",
            entity_id=run.id,
            data={"kind": run.kind},
        )
        await self.db.flush()
        return await self.get_run(run.id)
