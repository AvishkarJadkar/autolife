"""Runs workflows: claims queued runs, executes their steps, pauses for approvals, schedules.

Execution happens in the background worker. Each step runs in two transactions: one marks it
running (so the UI shows progress during a slow AI step), the next runs it and stores its result
together with any approvals it created, so a crash never leaves half a step behind. Runs are
claimed with SKIP LOCKED, so several workers can share the queue.
"""

import asyncio
import logging
import uuid
from datetime import timedelta

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.ai.permissions import is_off
from app.ai.types import ProviderError
from app.automation.base import REGISTRY_WORKFLOWS, AutomationError, RunContext, StepResult
from app.automation.schedule import next_run
from app.core.errors import AppError
from app.core.timeutil import utcnow
from app.db.session import session_scope
from app.integrations.google.http import GoogleError
from app.models import (
    ActionApproval,
    AutomationRun,
    AutomationRunStep,
    AutomationWorkflow,
    Notification,
    UserProfile,
)
from app.schemas.reminders import NotificationOut
from app.services.context import UserContext
from app.services.realtime import publish

logger = logging.getLogger(__name__)

ACTIVE = ("queued", "running", "waiting")
STALE_AFTER = timedelta(minutes=20)
RETRY_DELAY_SECONDS = 5.0


# ── creating and steering runs (called from the API and the scheduler) ───────────────


async def start_run(
    db: AsyncSession,
    wf_row: AutomationWorkflow,
    trigger: str,
    run_input: dict | None = None,
    title: str | None = None,
) -> AutomationRun:
    wf = REGISTRY_WORKFLOWS[wf_row.kind]
    now = utcnow()
    run = AutomationRun(
        id=uuid.uuid4(),
        user_id=wf_row.user_id,
        workflow_id=wf_row.id,
        kind=wf.kind,
        trigger=trigger,
        status="queued",
        title=(title or wf.name)[:200],
        state={"input": run_input} if run_input else {},
        queued_at=now,
    )
    db.add(run)
    for i, step in enumerate(wf.steps):
        db.add(
            AutomationRunStep(
                user_id=wf_row.user_id, run_id=run.id, position=i, key=step.key, title=step.title
            )
        )
    wf_row.last_run_at = now
    await db.flush()
    logger.info("queued %s run %s (%s)", wf.kind, run.id, trigger)
    return run


async def has_active_run(
    db: AsyncSession,
    workflow_id: uuid.UUID,
    statuses=ACTIVE,
    input_match: tuple[str, str] | None = None,
) -> bool:
    cond = [AutomationRun.workflow_id == workflow_id, AutomationRun.status.in_(statuses)]
    if input_match:
        key, value = input_match
        cond.append(AutomationRun.state["input"][key].astext == value)
    stmt = select(exists().where(*cond))
    return bool((await db.execute(stmt)).scalar())


async def cancel_run(db: AsyncSession, run: AutomationRun) -> None:
    """Stop a run. Proposed actions that are still pending are withdrawn (never executed)."""
    if run.status not in ACTIVE:
        raise AppError(f"This run already {run.status}.", code="run_not_active")
    run.status = "cancelled"
    run.waiting_for = None
    run.finished_at = utcnow()
    run.locked_at = None
    run.summary = "Cancelled."
    for a in await _approvals(db, run.id):
        if a.status == "pending":
            a.status = "expired"
            a.error = "Withdrawn: the automation run was cancelled."
    for s in await _steps(db, run.id):
        if s.status in ("pending", "running", "waiting"):
            s.status = "skipped"


async def approval_decided(db: AsyncSession, run_id: uuid.UUID) -> None:
    """After the user approves or declines one of a run's proposals: resume the run once
    nothing is pending any more."""
    run = (
        await db.execute(select(AutomationRun).where(AutomationRun.id == run_id).with_for_update())
    ).scalar_one_or_none()
    if run is None or run.status != "waiting" or run.waiting_for != "approval":
        return
    now = utcnow()
    if any(a.status == "pending" and a.expires_at > now for a in await _approvals(db, run_id)):
        return
    run.status, run.waiting_for, run.queued_at = "queued", None, now


async def answer_questions(db: AsyncSession, run: AutomationRun, answers: list[str] | None) -> None:
    """Store the user's answers (None = skip the questions) and resume the run: the step that
    asked runs again and sees them."""
    if run.status != "waiting" or run.waiting_for != "input":
        raise AppError("This run isn't waiting for answers.", code="run_not_waiting")
    steps = await _steps(db, run.id)
    row = next(s for s in steps if s.position == run.current_step)
    questions = run.state.get(row.key, {}).get("questions", [])
    pairs = []
    if answers is not None:
        if len(answers) != len(questions):
            raise AppError("Answer each question (leave one blank to skip it).", code="bad_answers")
        pairs = [
            {"question": q, "answer": a.strip()[:1000]}
            for q, a in zip(questions, answers, strict=True)
            if a.strip()
        ]
    all_answers = {**run.state.get("answers", {}), row.key: pairs}
    run.state = {**run.state, "answers": all_answers}
    row.status = "pending"
    row.detail = f"Answered {len(pairs)} question(s)" if pairs else "Questions skipped"
    run.status, run.waiting_for, run.queued_at = "queued", None, utcnow()


# ── execution ─────────────────────────────────────────────────────────────────────────


async def claim_next() -> uuid.UUID | None:
    async with session_scope(system=True) as db:
        run = (
            await db.execute(
                select(AutomationRun)
                .where(AutomationRun.status == "queued")
                .order_by(AutomationRun.queued_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
        ).scalar_one_or_none()
        if run is None:
            return None
        now = utcnow()
        run.status = "running"
        run.locked_at = now
        run.started_at = run.started_at or now
        return run.id


async def run_pending(max_runs: int = 10) -> int:
    """Execute queued runs one after another (the worker calls this every few seconds)."""
    done = 0
    while done < max_runs:
        run_id = await claim_next()
        if run_id is None:
            break
        await execute(run_id)
        done += 1
    return done


class _Cancelled(Exception):
    """The run was cancelled while a step was running; its result is discarded."""


async def execute(run_id: uuid.UUID) -> None:
    to_publish: list[tuple[uuid.UUID, NotificationOut]] = []
    try:
        while await _advance(run_id, to_publish):
            pass
    finally:
        for user_id, n in to_publish:
            try:
                await publish(user_id, "notification", n.model_dump(mode="json"))
            except Exception:
                logger.exception("could not push automation notification")


async def _load(db: AsyncSession, run_id: uuid.UUID, *, lock: bool) -> AutomationRun:
    stmt = (
        select(AutomationRun)
        .where(AutomationRun.id == run_id)
        .options(selectinload(AutomationRun.steps))
    )
    if lock:
        # Fresh values (another request may have cancelled the run meanwhile).
        stmt = stmt.with_for_update(of=AutomationRun).execution_options(populate_existing=True)
    return (await db.execute(stmt)).scalar_one()


async def _context(db: AsyncSession, run: AutomationRun) -> RunContext:
    profile = await db.get(UserProfile, run.user_id)
    tz = profile.timezone if profile else "UTC"
    name = profile.display_name if profile else ""
    return RunContext(db, UserContext(run.user_id, tz, actor="assistant"), run, name)


async def _advance(run_id: uuid.UUID, out: list[tuple[uuid.UUID, NotificationOut]]) -> bool:
    """Do one unit of work on a running run. Returns False when the run stops for now."""
    # 1) Look at the current step; finish, or resume after approvals, or mark it running.
    async with session_scope(system=True) as db:
        run = await _load(db, run_id, lock=True)
        if run.status != "running":
            return False
        wf = REGISTRY_WORKFLOWS[run.kind]
        if run.current_step >= len(wf.steps):
            await _finish(db, run, out)
            return False
        row = run.steps[run.current_step]
        if row.status == "waiting":
            return await _resume_after_approvals(db, run, row)
        row.status = "running"
        row.attempts += 1
        row.started_at = utcnow()
        run.locked_at = utcnow()
        index, attempt = run.current_step, row.attempts
        owner = run.user_id
    step = wf.steps[index]

    # 2) Run it, and store the result in the same transaction as its side effects. The step
    #    (and any AI tool call in it) runs as the run's owner: row-level security applies.
    try:
        async with session_scope(user_id=owner) as db:
            run = await _load(db, run_id, lock=False)
            rc = await _context(db, run)
            rc.final_attempt = attempt > step.retries
            result = await step.run(rc)
            run = await _load(db, run_id, lock=True)  # re-read: was it cancelled meanwhile?
            if run.status != "running":
                raise _Cancelled()
            _apply(run, run.steps[index], step.key, result)
            if result.ask:
                await _notify(
                    db,
                    run,
                    out,
                    f"{run.title}: a few questions first",
                    "Answer them so the plan fits you, or skip them.",
                )
                return False
            if result.wait_for:
                await _notify(
                    db,
                    run,
                    out,
                    f"{run.title}: your approval is needed",
                    f"{len(result.wait_for)} proposed action(s) are waiting for you.",
                )
                return False
            if result.stop:
                await _finish(db, run, out)
                return False
        return True
    except _Cancelled:
        return False
    except Exception as exc:
        transient = _is_transient(exc)
        known = isinstance(exc, AppError | ProviderError)  # messages safe to show
        message = exc.message if known else None  # type: ignore[attr-defined]
        if not known:
            logger.exception("automation step %s/%s crashed", run_id, step.key)
        else:
            logger.warning("automation step %s/%s failed: %s", run_id, step.key, exc.message)
        retry = transient and attempt <= step.retries
        async with session_scope(system=True) as db:
            run = await _load(db, run_id, lock=True)
            if run.status != "running":
                return False
            row = run.steps[index]
            row.error = message or "Internal error."
            if retry:
                row.status = "pending"
                row.detail = "Retrying after a temporary error…"
            else:
                row.status = "failed"
                row.finished_at = utcnow()
                await _fail(
                    db, run, message or "The step failed because of an internal error.", out
                )
        if retry:
            await asyncio.sleep(RETRY_DELAY_SECONDS)
            return True
        return False


def _apply(run: AutomationRun, row: AutomationRunStep, key: str, r: StepResult) -> None:
    output = dict(r.output)
    if r.wait_for:
        output["approval_ids"] = [str(i) for i in r.wait_for]
    run.state = {**run.state, key: output}  # new dict: JSONB changes must be reassigned
    row.detail = r.detail[:500]
    row.error = None
    if r.summary:
        run.summary = r.summary[:500]
    if r.report:
        run.report = r.report
    if r.ask:
        output["questions"] = [q[:300] for q in r.ask]
        run.state = {**run.state, key: output}
    if r.wait_for or r.ask:
        row.status = "waiting"
        run.status = "waiting"
        run.waiting_for = "input" if r.ask else "approval"
        run.locked_at = None
        return
    row.status = "succeeded"
    row.finished_at = utcnow()
    run.current_step += 1
    if r.stop:
        for later in run.steps[run.current_step :]:
            later.status = "skipped"
        run.current_step = len(run.steps)


async def _resume_after_approvals(
    db: AsyncSession, run: AutomationRun, row: AutomationRunStep
) -> bool:
    ids = {uuid.UUID(i) for i in run.state.get(row.key, {}).get("approval_ids", [])}
    approvals = [a for a in await _approvals(db, run.id) if a.id in ids]
    now = utcnow()
    for a in approvals:
        if a.status == "pending" and a.expires_at <= now:
            a.status = "expired"
    if any(a.status == "pending" for a in approvals):
        run.status, run.waiting_for, run.locked_at = "waiting", "approval", None  # too early
        return False
    decisions = {str(a.id): a.status for a in approvals}
    done = sum(1 for s in decisions.values() if s == "executed")
    declined = sum(1 for s in decisions.values() if s == "rejected")
    other = len(decisions) - done - declined
    parts = [f"{done} approved", f"{declined} declined"] + ([f"{other} not done"] if other else [])
    run.state = {**run.state, row.key: {**run.state.get(row.key, {}), "decisions": decisions}}
    row.status = "succeeded"
    row.detail = ", ".join(parts)
    row.finished_at = now
    run.current_step += 1
    return True


async def _finish(db: AsyncSession, run: AutomationRun, out) -> None:
    run.status = "succeeded"
    run.waiting_for = None
    run.finished_at = utcnow()
    run.locked_at = None
    run.summary = run.summary or "Done."
    await _notify(db, run, out, f"{run.title} is ready", run.summary)


async def _fail(db: AsyncSession, run: AutomationRun, message: str, out) -> None:
    run.status = "failed"
    run.waiting_for = None
    run.error = message
    run.finished_at = utcnow()
    run.locked_at = None
    for later in run.steps[run.current_step + 1 :]:
        later.status = "skipped"
    await _notify(db, run, out, f"{run.title} failed", message)


async def _notify(db: AsyncSession, run: AutomationRun, out, title: str, body: str) -> None:
    n = Notification(
        user_id=run.user_id,
        type="automation",
        title=title[:300],
        body=body,
        link=f"/automations?run={run.id}",
        data={"run_id": str(run.id), "kind": run.kind, "status": run.status},
    )
    db.add(n)
    await db.flush()
    out.append((run.user_id, NotificationOut.model_validate(n)))


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, AutomationError):
        return False
    if isinstance(exc, ProviderError):
        return bool(exc.retryable) or exc.code in (
            "ai_rate_limited",
            "ai_timeout",
            "ai_unreachable",
        )
    if isinstance(exc, GoogleError):
        return (exc.status or 0) >= 500 or exc.status == 429 or exc.code == "google_timeout"
    return False


async def _approvals(db: AsyncSession, run_id: uuid.UUID) -> list[ActionApproval]:
    stmt = select(ActionApproval).where(ActionApproval.automation_run_id == run_id)
    return list((await db.execute(stmt)).scalars())


async def _steps(db: AsyncSession, run_id: uuid.UUID) -> list[AutomationRunStep]:
    stmt = select(AutomationRunStep).where(AutomationRunStep.run_id == run_id)
    return list((await db.execute(stmt)).scalars())


# ── scheduling and recovery (the worker calls this every ~30 s) ─────────────────────────


async def schedule_due() -> int:
    """Start runs for workflows whose scheduled time has come, then set their next time.
    After downtime a missed schedule runs once, not once per missed slot."""
    started = 0
    async with session_scope(system=True) as db:
        now = utcnow()
        due = (
            (
                await db.execute(
                    select(AutomationWorkflow)
                    .where(
                        AutomationWorkflow.enabled.is_(True),
                        AutomationWorkflow.next_run_at <= now,
                    )
                    .with_for_update(skip_locked=True)
                    .limit(100)
                )
            )
            .scalars()
            .all()
        )
        for wf_row in due:
            if (
                wf_row.kind not in REGISTRY_WORKFLOWS
                or not REGISTRY_WORKFLOWS[wf_row.kind].schedulable
            ):
                wf_row.enabled = False
                continue
            # A workflow whose action the user turned off waits until they turn it back on.
            revoked = [
                t
                for t in REGISTRY_WORKFLOWS[wf_row.kind].tools
                if await is_off(db, wf_row.user_id, t)
            ]
            if not revoked and not await has_active_run(db, wf_row.id, ("queued", "running")):
                await start_run(db, wf_row, "schedule")
                started += 1
            profile = await db.get(UserProfile, wf_row.user_id)
            wf_row.next_run_at = next_run(
                wf_row.schedule, profile.timezone if profile else "UTC", now
            )
    return started


async def recover() -> None:
    """Re-queue runs whose worker died mid-step, and wake runs whose proposals all expired."""
    async with session_scope(system=True) as db:
        now = utcnow()
        stale = (
            (
                await db.execute(
                    select(AutomationRun)
                    .where(
                        AutomationRun.status == "running",
                        AutomationRun.locked_at < now - STALE_AFTER,
                    )
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        for run in stale:
            logger.warning("re-queueing automation run %s after a worker stopped", run.id)
            run.status, run.queued_at, run.locked_at = "queued", now, None
            for s in await _steps(db, run.id):
                if s.status == "running":
                    s.status = "pending"
        pending_live = (
            select(ActionApproval.id)
            .where(
                ActionApproval.automation_run_id == AutomationRun.id,
                ActionApproval.status == "pending",
                ActionApproval.expires_at > now,
            )
            .exists()
        )
        waiting = (
            (
                await db.execute(
                    select(AutomationRun)
                    .where(
                        AutomationRun.status == "waiting",
                        AutomationRun.waiting_for == "approval",
                        ~pending_live,
                    )
                    .with_for_update(skip_locked=True)
                )
            )
            .scalars()
            .all()
        )
        for run in waiting:
            run.status, run.waiting_for, run.queued_at = "queued", None, now
