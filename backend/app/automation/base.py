"""Building blocks for workflows: steps, step results and the context a step runs in."""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.executor import create_approval, validation_message
from app.ai.permissions import is_off, off_message
from app.ai.tools.base import ToolEnv
from app.ai.tools.catalog import REGISTRY
from app.core.errors import AppError
from app.models import ActionApproval, AutomationRun
from app.services.context import UserContext


class AutomationError(AppError):
    """A step failed for a reason the user can act on. The message is shown as-is."""

    code = "automation_failed"


@dataclass
class StepResult:
    detail: str  # one line shown on the step, e.g. "12 tasks done, 3 overdue"
    output: dict[str, Any] = field(default_factory=dict)  # saved in run.state[step.key]
    wait_for: list[uuid.UUID] = field(default_factory=list)  # approvals the run waits for
    # Questions for the user; the run waits, then runs this step again with the answers.
    ask: list[str] = field(default_factory=list)
    stop: bool = False  # nothing more to do: remaining steps are skipped
    summary: str | None = None  # run summary (last step, or a step that stops the run)
    report: str | None = None  # Markdown report for the run


@dataclass
class RunContext:
    db: AsyncSession
    ctx: UserContext  # actor="assistant": changes are attributed to the automation
    run: AutomationRun
    display_name: str = ""
    final_attempt: bool = True  # False while the engine would still retry a transient error

    def fallback_ok(self, exc: Exception) -> bool:
        """Whether a step may degrade gracefully on `exc` now, instead of letting the engine
        retry it first (transient errors get their retry before any fallback)."""
        return self.final_attempt or not getattr(exc, "retryable", False)

    @property
    def state(self) -> dict[str, Any]:
        return self.run.state

    @property
    def input(self) -> dict[str, Any]:
        return self.run.state.get("input", {})

    def answers(self, step_key: str) -> list[dict[str, str]] | None:
        """The user's answers to this step's questions: [{question, answer}], [] when they
        skipped them, None when nothing was asked yet."""
        return self.run.state.get("answers", {}).get(step_key)

    @property
    def env(self) -> ToolEnv:
        return ToolEnv(self.db, self.ctx, None)

    async def propose(self, tool_name: str, args: dict[str, Any], reason: str) -> ActionApproval:
        """Create a pending approval for `tool_name(args)`, linked to this run. Runs the tool's
        own validation and checks first, so the user only sees actions that can actually run."""
        tool = REGISTRY[tool_name]
        if await is_off(self.db, self.run.user_id, tool_name):
            raise AutomationError(off_message(tool))
        try:
            parsed = tool.args.model_validate(args)
        except ValidationError as exc:
            raise AutomationError(f"Invalid proposal: {validation_message(exc)}") from exc
        env = self.env
        if tool.check:
            await tool.check(env, parsed)
        preview = await tool.preview(env, parsed)
        approval = await create_approval(env, tool, parsed, preview, reason)
        approval.automation_run_id = self.run.id
        await self.db.flush()
        return approval


StepFn = Callable[[RunContext], Awaitable[StepResult]]


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    run: StepFn
    retries: int = 1  # extra attempts after a transient failure (AI or Google hiccup)


@dataclass(frozen=True)
class Workflow:
    kind: str
    name: str
    description: str
    steps: tuple[Step, ...]
    default_schedule: dict[str, Any]  # {"weekdays": [...], "time": "HH:MM"}; {} = not schedulable
    needs: tuple[str, ...] = ()  # "ai", "gmail": shown in the UI
    # Tools the workflow exists to propose: if the user turned one off, it can't run.
    tools: tuple[str, ...] = ()
    # Runs of a workflow with input (e.g. one goal) may run side by side, one per input value.
    input_key: str | None = None

    @property
    def schedulable(self) -> bool:
        return bool(self.default_schedule)


REGISTRY_WORKFLOWS: dict[str, Workflow] = {}


def register(wf: Workflow) -> Workflow:
    REGISTRY_WORKFLOWS[wf.kind] = wf
    return wf
