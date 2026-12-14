"""Goal planning: turn one goal into milestones, tasks with deadlines and a weekly time block.

1. Understand the goal: the goal, what's already planned for it, and how busy the next weeks are.
2. Draft the plan with the user's AI model. If something essential is unknown (current level,
   time available), it asks up to three questions first; the run waits for the answers (or a
   skip) and then drafts the plan.
3. Propose it: one approval adds the milestones and tasks; a second, separate one adds a
   recurring focus session at a time that's free in the user's calendar. Each can be declined.
4. Wrap up with a report. Progress is then tracked by the goal itself (milestones and tasks) and
   shows up in the weekly review.
"""

import json
import logging
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select

from app.automation.base import AutomationError, RunContext, Step, StepResult, Workflow, register
from app.automation.llm import ask_structured
from app.core.errors import AppError, NotFoundError
from app.core.timeutil import local_today, zone
from app.models import Task, UserProfile
from app.services.calendar import CalendarService
from app.services.goals import GoalService

logger = logging.getLogger(__name__)

MAX_MILESTONES = 6
MAX_TASKS_PER_MILESTONE = 6
MAX_TASKS = 24
PRIORITIES = {"low", "medium", "high", "critical"}
WINDOWS = {"morning": (time(7, 0), time(12, 0)), "afternoon": (time(12, 0), time(17, 0)),
           "evening": (time(17, 0), time(21, 0))}  # fmt: skip
BYDAY = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]

SYSTEM = (
    "You are AutoLife, a personal chief of staff, helping the user plan how to reach a goal. "
    "Make the plan realistic for someone with a normal life: concrete milestones, small specific "
    "tasks (each doable in one sitting), sensible deadlines between today and the target date, "
    "spread out rather than front-loaded, and a weekly rhythm of focus sessions. Build on what is "
    "already planned instead of repeating it. Write in the language of the goal's title."
)
SCHEMA = {
    "type": "object",
    "properties": {
        "questions": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Only when essential facts are missing; otherwise empty.",
        },
        "summary": {"type": "string", "description": "One or two sentences on the approach."},
        "assumptions": {"type": "array", "items": {"type": "string"}},
        "milestones": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "due_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "due_date": {"type": "string", "description": "YYYY-MM-DD"},
                                "priority": {"enum": sorted(PRIORITIES)},
                            },
                            "required": ["title"],
                        },
                    },
                },
                "required": ["title", "tasks"],
            },
        },
        "sessions": {
            "type": "object",
            "description": "Weekly focus time for this goal.",
            "properties": {
                "per_week": {"type": "integer", "minimum": 0, "maximum": 7},
                "minutes": {"type": "integer", "minimum": 15, "maximum": 180},
                "time_of_day": {"enum": sorted(WINDOWS)},
            },
        },
    },
    "required": ["milestones"],
}


# ── 1. understand ─────────────────────────────────────────────────────────────────────


async def _understand(rc: RunContext) -> StepResult:
    goal_id = rc.input.get("goal_id")
    try:
        goal = await GoalService(rc.db, rc.ctx).get(goal_id)
    except (NotFoundError, ValueError) as exc:
        raise AutomationError("That goal no longer exists.") from exc
    if goal.status != "active":
        raise AutomationError(f"“{goal.title}” is {goal.status}. Reopen it to plan it.")
    today = local_today(rc.ctx.timezone)
    open_tasks = list(
        (
            await rc.db.execute(
                select(Task.title)
                .where(
                    Task.user_id == rc.ctx.user_id,
                    Task.goal_id == goal.id,
                    Task.deleted_at.is_(None),
                    Task.status.in_(("todo", "in_progress")),
                )
                .order_by(Task.created_at)
                .limit(30)
            )
        ).scalars()
    )
    # How busy the next two weeks are, so the plan doesn't assume free evenings that aren't.
    tz = zone(rc.ctx.timezone)
    start = datetime.combine(today, time.min, tzinfo=tz)
    occ = await CalendarService(rc.db, rc.ctx).occurrences(start, start + timedelta(days=14))
    busy_hours = round(
        sum((o.end - o.start).total_seconds() for o in occ if not o.all_day) / 3600, 1
    )
    context = {
        "today": today.isoformat(),
        "goal": {
            "title": goal.title,
            "description": goal.description,
            "category": goal.category,
            "target_date": goal.target_date.isoformat() if goal.target_date else None,
        },
        "existing_milestones": [
            {
                "title": m.title,
                "due_date": m.due_date.isoformat() if m.due_date else None,
                "done": m.completed_at is not None,
            }
            for m in goal.milestones
        ],  # fmt: skip
        "open_tasks_for_goal": open_tasks,
        "calendar_next_14_days": {"events": len(occ), "hours_booked": busy_hours},
    }
    detail = f"“{goal.title}”"
    if goal.target_date:
        detail += f", target {goal.target_date:%d %b %Y}"
    if goal.milestones or open_tasks:
        detail += f"; {len(goal.milestones)} milestones and {len(open_tasks)} open tasks so far"
    return StepResult(detail, output={"context": context, "goal_title": goal.title})


# ── 2. draft ──────────────────────────────────────────────────────────────────────────


def _date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def validate_plan(raw: dict[str, Any], today: date, target: date | None) -> dict[str, Any]:
    """Keep the model's plan within sane bounds: dates between today and the target (or a year
    out), deadlines in order, tasks due no later than their milestone, limited counts."""
    horizon = target if target and target > today else today + timedelta(days=365)

    def clamp(d: date | None, upper: date) -> date | None:
        if d is None:
            return None
        return min(max(d, today), upper)

    milestones = []
    total = 0
    prev = today
    for m in (raw.get("milestones") or [])[:MAX_MILESTONES]:
        if not isinstance(m, dict):
            continue
        title = str(m.get("title") or "").strip()[:200]
        if not title:
            continue
        due = clamp(_date(m.get("due_date")), horizon)
        if due is not None:
            due = max(due, prev)
            prev = due
        tasks = []
        for t in (m.get("tasks") or [])[:MAX_TASKS_PER_MILESTONE]:
            if total >= MAX_TASKS or not isinstance(t, dict):
                break
            t_title = str(t.get("title") or "").strip()[:300]
            if not t_title:
                continue
            prio = t.get("priority") if t.get("priority") in PRIORITIES else "medium"
            t_due = clamp(_date(t.get("due_date")), due or horizon)
            tasks.append(
                {
                    "title": t_title,
                    "due_date": t_due.isoformat() if t_due else None,
                    "priority": prio,
                }
            )
            total += 1
        milestones.append(
            {"title": title, "due_date": due.isoformat() if due else None, "tasks": tasks}
        )

    sessions = None
    s = raw.get("sessions")
    if isinstance(s, dict):
        try:
            per_week = int(s.get("per_week") or 0)
            minutes = int(s.get("minutes") or 0)
        except (TypeError, ValueError):
            per_week = minutes = 0
        if 1 <= per_week <= 7 and 15 <= minutes <= 180:
            tod = s.get("time_of_day") if s.get("time_of_day") in WINDOWS else "evening"
            sessions = {"per_week": per_week, "minutes": minutes, "time_of_day": tod}
    assumptions = [str(x).strip()[:200] for x in (raw.get("assumptions") or [])]
    return {
        "summary": str(raw.get("summary") or "").strip()[:500],
        "assumptions": [x for x in assumptions if x][:4],
        "milestones": milestones,
        "sessions": sessions,
    }


async def _draft(rc: RunContext) -> StepResult:
    ctx = rc.state["understand"]["context"]
    answers = rc.answers("draft")
    prompt: dict[str, Any] = {**ctx}
    if answers is None:
        instruction = (
            "If one to three essential facts are missing to make a good plan (for example the "
            "user's current level, how much time they have per week, or what 'done' means), "
            "return only those questions and no milestones. Otherwise return the plan with an "
            "empty questions list."
        )
    else:
        prompt["answers_from_user"] = answers
        instruction = (
            "Return the plan now with an empty questions list. "
            + ("Use the user's answers. " if answers else "The user skipped the questions. ")
            + "Where something is still unknown, make a reasonable assumption and list it."
        )
    raw = await ask_structured(
        rc.db,
        rc.ctx.user_id,
        system=SYSTEM + " " + instruction,
        prompt=json.dumps(prompt, ensure_ascii=False),
        name="goal_plan",
        description="Submit questions or the plan for this goal.",
        schema=SCHEMA,
        max_tokens=6000,
    )
    questions = [str(q).strip()[:300] for q in (raw.get("questions") or []) if str(q).strip()][:3]
    if questions and answers is None and not raw.get("milestones"):
        return StepResult(f"{len(questions)} question(s) for you first", ask=questions)

    today = local_today(rc.ctx.timezone)
    target = _date(ctx["goal"]["target_date"])
    plan = validate_plan(raw, today, target)
    if not plan["milestones"]:
        raise AutomationError("The AI model didn't produce a usable plan. Try running it again.")
    n_tasks = sum(len(m["tasks"]) for m in plan["milestones"])
    detail = f"{len(plan['milestones'])} milestones, {n_tasks} tasks"
    if plan["sessions"]:
        s = plan["sessions"]
        detail += f", {s['per_week']}× {s['minutes']} min a week"
    return StepResult(detail, output=plan)


# ── 3. propose ────────────────────────────────────────────────────────────────────────


async def find_session_slot(
    rc: RunContext, per_week: int, minutes: int, time_of_day: str, until: date | None
) -> dict[str, Any] | None:
    """A time of day that is free on `per_week` different weekdays over the next 7 days, spread
    across the week. Checked against the calendar so the series never overlaps anything."""
    tz = zone(rc.ctx.timezone)
    profile = await rc.db.get(UserProfile, rc.ctx.user_id)
    lo, hi = WINDOWS[time_of_day]
    # Respect working hours for daytime sessions; evenings are personal time anyway.
    if time_of_day != "evening" and profile and profile.work_start and profile.work_end:
        lo, hi = max(lo, profile.work_start), min(hi, profile.work_end)
    cal = CalendarService(rc.db, rc.ctx)
    first = local_today(rc.ctx.timezone) + timedelta(days=1)
    days = [first + timedelta(days=i) for i in range(7)]
    best: tuple[int, time, list[date]] | None = None
    slot = datetime.combine(first, lo)
    while (slot + timedelta(minutes=minutes)).time() <= hi and slot.date() == first:
        t = slot.time()
        free = []
        for d in days:
            start = datetime.combine(d, t, tzinfo=tz)
            if not await cal.conflicts(start, start + timedelta(minutes=minutes)):
                free.append(d)
        if best is None or len(free) > best[0]:
            best = (len(free), t, free)
        if len(free) == 7:
            break
        slot += timedelta(minutes=30)
    if best is None or best[0] < per_week:
        return None
    _, t, free = best
    free.sort(key=lambda d: d.weekday())
    chosen = [free[round(i * len(free) / per_week)] for i in range(per_week)]
    chosen.sort()
    start = datetime.combine(chosen[0], t)
    rule = "FREQ=WEEKLY;BYDAY=" + ",".join(
        BYDAY[d.weekday()] for d in sorted(chosen, key=lambda d: d.weekday())
    )
    if until:
        rule += f";UNTIL={until:%Y%m%d}T235959"  # local end of the target day
    return {
        "start": start.isoformat(timespec="minutes"),
        "end": (start + timedelta(minutes=minutes)).isoformat(timespec="minutes"),
        "rule": rule,
        "days": [BYDAY[d.weekday()] for d in sorted(chosen, key=lambda d: d.weekday())],
    }  # fmt: skip


async def _propose(rc: RunContext) -> StepResult:
    plan = rc.state["draft"]
    goal_id = rc.input["goal_id"]
    title = rc.state["understand"]["goal_title"]
    approval = await rc.propose(
        "apply_goal_plan",
        {"goal_id": goal_id, "milestones": plan["milestones"]},
        reason="Goal planning drafted these milestones and tasks. Nothing is added unless you "
        "approve it.",
    )
    ids = [approval.id]
    session_note = None
    session = None
    if plan.get("sessions"):
        s = plan["sessions"]
        target = rc.state["understand"]["context"]["goal"]["target_date"]
        slot = await find_session_slot(
            rc, s["per_week"], s["minutes"], s["time_of_day"], _date(target)
        )
        if slot is None:
            session_note = "No time was free often enough for weekly focus sessions."
        else:
            try:
                ev = await rc.propose(
                    "create_calendar_event",
                    {
                        "title": f"Focus: {title}"[:300],
                        "start": slot["start"],
                        "end": slot["end"],
                        "recurrence_rule": slot["rule"],
                        "description": "Weekly time for this goal, planned by AutoLife.",
                    },
                    reason="A recurring focus session at a time that's free in your calendar. "
                    "Approve it separately from the plan, or decline it.",
                )
                ids.append(ev.id)
                session = {**slot, "approval_id": str(ev.id)}
            except AppError as exc:
                session_note = f"Couldn't propose focus sessions: {exc.message}"
    detail = f"{len(ids)} proposal(s) waiting for your approval"
    if session_note:
        detail += f". {session_note}"
    return StepResult(
        detail,
        output={
            "plan_approval_id": str(approval.id),
            "session": session,
            "session_note": session_note,
        },
        wait_for=ids,
    )


# ── 4. wrap up ────────────────────────────────────────────────────────────────────────


async def _finish(rc: RunContext) -> StepResult:
    plan = rc.state["draft"]
    prop = rc.state["propose"]
    decisions = prop.get("decisions", {})
    title = rc.state["understand"]["goal_title"]
    plan_status = decisions.get(prop["plan_approval_id"])
    session = prop.get("session")
    session_status = decisions.get(session["approval_id"]) if session else None

    lines = [f"## Plan for {title}", ""]
    if plan["summary"]:
        lines += [plan["summary"], ""]
    for m in plan["milestones"]:
        due = f" — by {date.fromisoformat(m['due_date']):%d %b}" if m["due_date"] else ""
        lines.append(f"### {m['title']}{due}")
        for t in m["tasks"]:
            t_due = f" (due {date.fromisoformat(t['due_date']):%d %b})" if t["due_date"] else ""
            lines.append(f"- {t['title']}{t_due}")
        lines.append("")
    if plan["assumptions"]:
        lines += ["### Assumptions", *[f"- {a}" for a in plan["assumptions"]], ""]
    if session:
        lines.append(
            f"**Focus sessions:** {', '.join(session['days'])} at {session['start'][11:16]}"
        )
    elif prop.get("session_note"):
        lines.append(f"_{prop['session_note']}_")

    added = plan_status == "executed"
    parts = ["Plan added to your goal" if added else "Plan not added"]
    if session:
        parts.append(
            "focus sessions added" if session_status == "executed" else "focus sessions not added"
        )
    summary = f"{', '.join(parts)}."
    if added:
        summary += " Progress now updates as you complete its tasks."
    return StepResult(summary, summary=summary, report="\n".join(lines).strip() + "\n")


register(
    Workflow(
        kind="goal_planning",
        name="Goal planning",
        description="Turns a goal into milestones, tasks with deadlines and weekly focus time "
        "that fits your calendar. Asks a few questions if needed; nothing is added until you "
        "approve it.",
        steps=(
            Step("understand", "Understand the goal", _understand),
            Step("draft", "Draft milestones and tasks", _draft),
            Step("propose", "Ask for your approval", _propose),
            Step("finish", "Wrap up", _finish),
        ),
        default_schedule={},
        needs=("ai",),
        input_key="goal_id",
    )
)
