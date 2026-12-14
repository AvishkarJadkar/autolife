# ruff: noqa: E501  (a table of user-facing copy reads best one entry per line)
"""What the assistant (and automations) may do with each tool, per user.

Every tool has a default that follows from its risk level:

- read: "auto" (looking at your data needs no approval)
- reversible: "ask", or "auto" when the user chose "Make reversible changes freely"
- consequential: "ask" (always; it can never be made automatic)

A user can override that per tool within the modes the risk allows, and turn any tool
"off". Off is a revocation: the assistant is told it can't use the tool, automations
can't propose it, and approvals already waiting for it can't be carried out.
"""

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.base import Tool
from app.models import AIToolPermission

Mode = Literal["auto", "ask", "off"]


@dataclass(frozen=True)
class ToolInfo:
    label: str
    group: str
    description: str


GROUPS = [
    "Planning",
    "Tasks",
    "Reminders",
    "Calendar",
    "Journal",
    "Goals & habits",
    "Memory",
    "Email",
]

# User-facing names and descriptions (the catalog's own descriptions are written for the model).
INFO: dict[str, ToolInfo] = {
    "get_today_overview": ToolInfo(
        "Read today's overview", "Planning", "Today's events, due tasks, reminders and habits."
    ),
    "get_planning_context": ToolInfo(
        "Read planning context",
        "Planning",
        "Your events, free time and tasks for a day, to plan it.",
    ),
    "propose_schedule": ToolInfo(
        "Add a day plan to your calendar",
        "Planning",
        "Focus blocks in free time, shown to you before anything is added.",
    ),
    "get_weekly_review": ToolInfo(
        "Read your week", "Planning", "Tasks, calendar load, habits and goals for a weekly review."
    ),
    "search_tasks": ToolInfo(
        "Search tasks", "Tasks", "Find your tasks by words, view, priority or tag."
    ),
    "create_task": ToolInfo("Create tasks", "Tasks", "Add new tasks."),
    "update_task": ToolInfo(
        "Edit tasks", "Tasks", "Change a task's title, notes, priority, status, due date or tags."
    ),
    "complete_task": ToolInfo("Complete tasks", "Tasks", "Mark tasks done."),
    "delete_task": ToolInfo("Delete tasks", "Tasks", "Remove tasks."),
    "list_reminders": ToolInfo("Read reminders", "Reminders", "See upcoming and missed reminders."),
    "create_reminder": ToolInfo(
        "Set reminders", "Reminders", "Add one-time or recurring reminders."
    ),
    "list_calendar_events": ToolInfo("Read calendar", "Calendar", "See your events."),
    "find_free_time": ToolInfo(
        "Find free time", "Calendar", "Look for open slots in your working hours."
    ),
    "create_calendar_event": ToolInfo(
        "Add events",
        "Calendar",
        "Put new events on your calendar. Events that clash always ask first.",
    ),
    "update_calendar_event": ToolInfo(
        "Move or rename events", "Calendar", "Change existing commitments."
    ),
    "delete_calendar_event": ToolInfo(
        "Delete events", "Calendar", "Remove events from your calendar."
    ),
    "search_journal": ToolInfo("Read journal", "Journal", "Search your journal entries."),
    "create_journal_entry": ToolInfo(
        "Write journal entries", "Journal", "Save entries written with you."
    ),
    "list_goals": ToolInfo("Read goals", "Goals & habits", "See goals, milestones and progress."),
    "create_goal": ToolInfo("Create goals", "Goals & habits", "Add goals with milestones."),
    "log_habit": ToolInfo("Check off habits", "Goals & habits", "Mark habits done for a day."),
    "search_memory": ToolInfo("Read memories", "Memory", "Look up what you asked it to remember."),
    "save_memory": ToolInfo(
        "Save memories",
        "Memory",
        "Remember facts about you. Suggestions it makes on its own always wait for you.",
    ),
    "search_emails": ToolInfo("Search email", "Email", "List and search your Gmail threads."),
    "read_email_thread": ToolInfo(
        "Read emails", "Email", "Read a thread's messages as plain text."
    ),
    "send_email": ToolInfo(
        "Send email", "Email", "Draft and send emails. You always see the full message first."
    ),
}


def info(tool: Tool) -> ToolInfo:
    return INFO.get(tool.name) or ToolInfo(tool.name.replace("_", " ").capitalize(), "Other", "")


def allowed_modes(tool: Tool) -> list[Mode]:
    if tool.risk == "read":
        return ["auto", "off"]
    if tool.risk == "consequential" or tool.always_confirm:
        return ["ask", "off"]
    return ["auto", "ask", "off"]


def default_mode(tool: Tool, autonomy: str) -> Mode:
    if tool.risk == "read":
        return "auto"
    if tool.risk == "reversible" and not tool.always_confirm and autonomy == "auto_reversible":
        return "auto"
    return "ask"


def effective_mode(tool: Tool, autonomy: str, overrides: dict[str, str]) -> Mode:
    mode = overrides.get(tool.name)
    if mode in allowed_modes(tool):
        return mode  # type: ignore[return-value]
    return default_mode(tool, autonomy)


async def load_overrides(db: AsyncSession, user_id: uuid.UUID) -> dict[str, str]:
    rows = await db.execute(
        select(AIToolPermission.tool_name, AIToolPermission.mode).where(
            AIToolPermission.user_id == user_id
        )
    )
    return {name: mode for name, mode in rows.all()}


async def is_off(db: AsyncSession, user_id: uuid.UUID, tool_name: str) -> bool:
    mode = await db.scalar(
        select(AIToolPermission.mode).where(
            AIToolPermission.user_id == user_id, AIToolPermission.tool_name == tool_name
        )
    )
    return mode == "off"


def off_message(tool: Tool) -> str:
    return (
        f"“{info(tool).label}” is turned off in Settings → Permissions, so this can't be done. "
        "Turn it back on there to allow it."
    )
