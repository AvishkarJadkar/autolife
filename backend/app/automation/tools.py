"""Actions only automations propose (the assistant's tool list doesn't include them).

They live in the same registry as the assistant's tools, so approving one goes through the normal
approval path: arguments re-validated, ownership checked by the services, activity recorded.
"""

import uuid
from datetime import date
from typing import Annotated

from pydantic import Field

from app.ai.tools.base import ApprovalPreview, Tool, ToolArgs, ToolEnv, ToolOutcome
from app.ai.tools.catalog import REGISTRY
from app.core.errors import AppError
from app.schemas.goals import MilestoneCreate
from app.schemas.tasks import Priority, TaskCreate
from app.services.goals import GoalService
from app.services.tasks import TaskService


class PlanTask(ToolArgs):
    title: Annotated[str, Field(min_length=1, max_length=300)]
    due_date: date | None = None
    priority: Priority = "medium"


class PlanMilestone(ToolArgs):
    title: Annotated[str, Field(min_length=1, max_length=200)]
    due_date: date | None = None
    tasks: Annotated[list[PlanTask], Field(max_length=8)] = []


class ApplyGoalPlanArgs(ToolArgs):
    goal_id: uuid.UUID
    milestones: Annotated[list[PlanMilestone], Field(min_length=1, max_length=8)]


async def _check(env: ToolEnv, a: ApplyGoalPlanArgs) -> None:
    goal = await GoalService(env.db, env.ctx).get(a.goal_id)  # NotFound for other users' goals
    if goal.status != "active":
        raise AppError(f"“{goal.title}” is {goal.status}, so it can't get a new plan.")


async def _run(env: ToolEnv, a: ApplyGoalPlanArgs) -> ToolOutcome:
    goals = GoalService(env.db, env.ctx)
    tasks = TaskService(env.db, env.ctx)
    goal = await goals.get(a.goal_id)
    task_count = 0
    for m in a.milestones:
        await goals.add_milestone(goal.id, MilestoneCreate(title=m.title, due_date=m.due_date))
        for t in m.tasks:
            await tasks.create(
                TaskCreate(
                    title=t.title,
                    due_date=t.due_date,
                    priority=t.priority,
                    goal_id=goal.id,
                    description=f"Milestone: {m.title}",
                )
            )
            task_count += 1
    return ToolOutcome(
        f"Added {len(a.milestones)} milestone(s) and {task_count} task(s) to “{goal.title}”",
        {"goal_id": str(goal.id), "milestones": len(a.milestones), "tasks": task_count},
        "/goals",
    )


async def _preview(env: ToolEnv, a: ApplyGoalPlanArgs) -> ApprovalPreview:
    goal = await GoalService(env.db, env.ctx).get(a.goal_id)
    n_tasks = sum(len(m.tasks) for m in a.milestones)
    fields = [("Goal", goal.title)]
    if goal.target_date:
        fields.append(("Target", f"{goal.target_date:%d %b %Y}"))
    fields.append(("Adds", f"{len(a.milestones)} milestones, {n_tasks} tasks"))
    return ApprovalPreview(
        f"Add a plan to “{goal.title}”",
        fields,
        extra={
            "goal_plan": [
                {
                    "title": m.title,
                    "due_date": m.due_date.isoformat() if m.due_date else None,
                    "tasks": [
                        {
                            "title": t.title,
                            "due_date": t.due_date.isoformat() if t.due_date else None,
                            "priority": t.priority,
                        }
                        for t in m.tasks
                    ],
                }
                for m in a.milestones
            ]
        },
    )


APPLY_GOAL_PLAN = Tool(
    "apply_goal_plan",
    "Add milestones and their tasks to a goal.",
    ApplyGoalPlanArgs,
    "reversible",
    _run,
    _preview,
    check=_check,
)

REGISTRY.setdefault(APPLY_GOAL_PLAN.name, APPLY_GOAL_PLAN)
