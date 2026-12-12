"""The assistant loop, tool policy, approvals and failure reporting, using a scripted model."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from app.ai.provider import set_provider_override
from app.ai.types import ProviderError
from tests.conftest import make_client, signup
from tests.fake_llm import ScriptedProvider, Turn, parse_sse

API = "/api/v1"


@pytest.fixture
def fake():
    def install(*steps):
        provider = ScriptedProvider(*steps)
        set_provider_override(provider)
        return provider

    yield install
    set_provider_override(None)


async def setup_user(client, autonomy: str = "auto_reversible") -> None:
    await client.patch(
        f"{API}/me/profile", json={"timezone": "UTC", "work_start": "00:00", "work_end": "23:59"}
    )
    await client.patch(f"{API}/me/preferences", json={"ai_autonomy": autonomy})


async def new_conversation(client) -> str:
    r = await client.post(f"{API}/assistant/conversations", json={})
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def chat(client, conv_id: str, text: str) -> list[tuple[str, dict]]:
    r = await client.post(
        f"{API}/assistant/conversations/{conv_id}/messages", json={"content": text}
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/event-stream")
    return parse_sse(r.text)


def names(events) -> list[str]:
    return [e for e, _ in events]


def of(events, name: str) -> list[dict]:
    return [d for e, d in events if e == name]


def next_15th() -> date:
    today = datetime.now(UTC).date()
    if today.day < 15:
        return today.replace(day=15)
    first_next = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
    return first_next.replace(day=15)


# ── status & not-configured ─────────────────────────────────────────────────────


async def test_status_without_provider(authed):
    body = (await authed.get(f"{API}/assistant/status")).json()
    assert body["configured"] is False
    assert body["provider"] == "none"


async def test_message_without_provider_reports_error(authed):
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "hello")
    assert names(events) == ["error"]
    assert of(events, "error")[0]["code"] == "ai_not_configured"


async def test_briefing_without_provider_is_503(authed):
    r = await authed.get(f"{API}/assistant/briefing")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ai_not_configured"


# ── exit criterion: natural language → real reminder ───────────────────────────


async def test_remind_me_creates_real_reminder(authed, fake):
    await setup_user(authed, "auto_reversible")
    due = next_15th()
    provider = fake(
        Turn(
            "Setting that up.",
            [
                (
                    "create_reminder",
                    {"title": "Pay electricity bill", "remind_at": f"{due.isoformat()}T09:00"},
                )
            ],
        ),
        Turn("Done — I'll remind you on the 15th at 9:00."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "Remind me to pay electricity bill on the 15th")

    assert names(events)[0] == "user_message"
    assert names(events)[-1] == "done"
    tool = of(events, "tool")[0]["execution"]
    assert tool["status"] == "succeeded"
    assert tool["tool_name"] == "create_reminder"
    assert tool["link"].startswith("/reminders?reminder=")

    reminders = (await authed.get(f"{API}/reminders?view=upcoming")).json()
    assert [r["title"] for r in reminders] == ["Pay electricity bill"]
    assert reminders[0]["created_by"] == "assistant"
    assert reminders[0]["remind_at"].startswith(f"{due.isoformat()}T09:00")

    # The model saw an explicit success result and the context block with the time.
    result = provider.last_tool_results()[0]
    assert result["is_error"] is False
    assert result["content"]["status"] == "succeeded"
    first_user = provider.seen[0][0]
    assert first_user.context and "Now:" in first_user.context and "(UTC" in first_user.context

    detail = (await authed.get(f"{API}/assistant/conversations/{conv}")).json()
    assert detail["conversation"]["title"] == "Remind me to pay electricity bill on the 15th"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "assistant"]
    assert detail["tool_executions"][0]["status"] == "succeeded"

    activity = (await authed.get(f"{API}/me/activity")).json()
    assert any(a["action"] == "reminder.created" and a["actor"] == "assistant" for a in activity)


# ── policy & approvals ──────────────────────────────────────────────────────────


async def test_ask_mode_requires_approval_then_executes(authed, fake):
    await setup_user(authed, "ask")
    due = datetime.now(UTC).date() + timedelta(days=2)
    provider = fake(
        Turn("", [("create_task", {"title": "Draft report", "due_date": due.isoformat()})]),
        Turn("It's ready for your approval."),
        Turn("Great, it's on your list."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "Add a task to draft the report")

    payload = of(events, "tool")[0]
    assert payload["execution"]["status"] == "approval_required"
    approval = payload["approval"]
    assert approval["status"] == "pending"
    assert approval["title"] == "Create task “Draft report”"
    assert {"label": "Task", "value": "Draft report"} in approval["preview"]["fields"]
    assert provider.last_tool_results()[0]["content"]["status"] == "awaiting_user_approval"
    # Nothing was created yet.
    assert (await authed.get(f"{API}/tasks")).json()["items"] == []

    pending = (await authed.get(f"{API}/approvals?status=pending")).json()
    assert [a["id"] for a in pending] == [approval["id"]]

    r = await authed.post(f"{API}/approvals/{approval['id']}/approve")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "executed"
    tasks = (await authed.get(f"{API}/tasks")).json()["items"]
    assert [t["title"] for t in tasks] == ["Draft report"]
    assert tasks[0]["created_by"] == "assistant"

    # Approving twice is refused.
    again = await authed.post(f"{API}/approvals/{approval['id']}/approve")
    assert again.status_code == 409

    # The decision is recorded in the conversation and reaches the model next turn.
    await chat(authed, conv, "thanks")
    events_seen = [m for m in provider.seen[-1] if m.role == "event"]
    assert events_seen and "approved" in events_seen[0].text
    detail = (await authed.get(f"{API}/assistant/conversations/{conv}")).json()
    assert "event" in [m["role"] for m in detail["messages"]]


async def test_consequential_actions_always_need_approval(authed, fake):
    await setup_user(authed, "auto_reversible")
    task = (await authed.post(f"{API}/tasks", json={"title": "Old task"})).json()
    fake(
        Turn("", [("delete_task", {"task_id": task["id"]})]),
        Turn("Waiting for your approval."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "delete the old task")
    approval = of(events, "tool")[0]["approval"]
    assert approval["status"] == "pending"
    assert approval["risk"] == "consequential"

    r = await authed.post(f"{API}/approvals/{approval['id']}/reject")
    assert r.json()["status"] == "rejected"
    # Still there.
    assert (await authed.get(f"{API}/tasks/{task['id']}")).status_code == 200


async def test_event_conflict_escalates_to_approval(authed, fake):
    await setup_user(authed, "auto_reversible")
    day = datetime.now(UTC).date() + timedelta(days=1)
    await authed.post(
        f"{API}/calendar/events",
        json={
            "title": "Standup",
            "start_at": f"{day}T10:00:00Z",
            "end_at": f"{day}T11:00:00Z",
        },
    )
    fake(
        Turn(
            "",
            [
                (
                    "create_calendar_event",
                    {"title": "Gym", "start": f"{day}T10:30", "end": f"{day}T11:30"},
                )
            ],
        ),
        Turn("That overlaps your standup, so it needs your approval."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "gym tomorrow 10:30")
    approval = of(events, "tool")[0]["approval"]
    assert approval and "Standup" in approval["reason"]


# ── failure reporting ───────────────────────────────────────────────────────────


async def test_invalid_arguments_are_reported_not_executed(authed, fake):
    await setup_user(authed)
    provider = fake(
        Turn("", [("create_task", {"priority": "urgent"})]),
        Turn("", [("no_such_tool", {})]),
        Turn("", [("create_task", None)]),
        Turn("Sorry, I couldn't create it."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "make a task")
    statuses = [t["execution"]["status"] for t in of(events, "tool")]
    assert statuses == ["invalid", "invalid", "invalid"]
    assert (await authed.get(f"{API}/tasks")).json()["items"] == []
    # Every failure was sent back to the model as an error.
    tool_msgs = [m for m in provider.seen[-1] if m.role == "tool"]
    assert all(r.is_error for m in tool_msgs for r in m.tool_results)
    assert "title" in tool_msgs[0].tool_results[0].content


async def test_failed_action_is_not_reported_as_success(authed, fake):
    await setup_user(authed)
    provider = fake(
        Turn("", [("complete_task", {"task_id": "00000000-0000-0000-0000-000000000000"})]),
        Turn("I couldn't find that task."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "complete it")
    execution = of(events, "tool")[0]["execution"]
    assert execution["status"] == "failed"
    assert execution["error"] == "Task not found"
    result = provider.last_tool_results()[0]
    assert result["is_error"] is True
    assert result["content"] == {"error": "Task not found"}


async def test_provider_error_is_surfaced(authed, fake):
    await setup_user(authed)
    fake(ProviderError("The AI provider is rate limiting requests.", code="ai_rate_limited"))
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "hi")
    assert names(events) == ["user_message", "assistant_start", "error", "done"]
    assert of(events, "error")[0]["code"] == "ai_rate_limited"
    detail = (await authed.get(f"{API}/assistant/conversations/{conv}")).json()
    assert [m["role"] for m in detail["messages"]] == ["user"]


async def test_retryable_error_retries_once(authed, fake):
    await setup_user(authed)
    fake(
        ProviderError("malformed", code="ai_malformed_tool_input", retryable=True),
        Turn("Hello!"),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "hi")
    assert "reset" in names(events)
    assert of(events, "assistant_message")[0]["text"] == "Hello!"


async def test_refusal_is_reported(authed, fake):
    await setup_user(authed)
    fake(Turn("", stop_reason="refusal"))
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "something")
    assert of(events, "error")[0]["code"] == "ai_refused"
    assert of(events, "assistant_message")[0]["status"] == "refused"


async def test_tool_rounds_are_bounded(authed, fake):
    await setup_user(authed)
    fake(*[Turn("", [("get_today_overview", {})]) for _ in range(8)])
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "loop")
    assert of(events, "error")[-1]["code"] == "too_many_steps"
    assert len(of(events, "tool")) == 8


# ── planning ────────────────────────────────────────────────────────────────────


async def test_plan_my_day_uses_real_data_and_applies_on_approval(authed, fake):
    await setup_user(authed, "auto_reversible")
    day = datetime.now(UTC).date() + timedelta(days=1)
    await authed.post(
        f"{API}/calendar/events",
        json={"title": "Client call", "start_at": f"{day}T13:00:00Z", "end_at": f"{day}T14:00:00Z"},
    )
    task = (
        await authed.post(
            f"{API}/tasks",
            json={"title": "Write proposal", "priority": "high", "due_date": day.isoformat()},
        )
    ).json()

    def plan_turn(messages):
        context = json.loads([m for m in messages if m.role == "tool"][-1].tool_results[0].content)
        # The planner saw the real event and the real task.
        assert [e["title"] for e in context["events"]] == ["Client call"]
        assert context["tasks_due_or_overdue"][0]["id"] == task["id"]
        return Turn(
            "",
            [
                (
                    "propose_schedule",
                    {
                        "date": day.isoformat(),
                        "summary": "Proposal first",
                        "blocks": [
                            {
                                "title": "Proposal",
                                "start": "12:30",
                                "end": "13:30",
                                "task_id": task["id"],
                            },
                        ],
                    },
                )
            ],
        )

    def fixed_turn(messages):
        result = json.loads([m for m in messages if m.role == "tool"][-1].tool_results[0].content)
        assert "overlaps the existing event" in result["error"]
        return Turn(
            "",
            [
                (
                    "propose_schedule",
                    {
                        "date": day.isoformat(),
                        "summary": "Proposal in the morning",
                        "blocks": [
                            {
                                "title": "Proposal",
                                "start": "09:00",
                                "end": "11:00",
                                "task_id": task["id"],
                            },
                            {"title": "Email", "start": "11:15", "end": "11:45"},
                        ],
                    },
                )
            ],
        )

    fake(
        Turn("", [("get_planning_context", {"date": day.isoformat()})]),
        plan_turn,
        fixed_turn,
        Turn("Here's a plan — approve it to add it to your calendar."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "Plan my day tomorrow")
    tools = of(events, "tool")
    assert [t["execution"]["status"] for t in tools] == [
        "succeeded",
        "failed",
        "approval_required",
    ]
    approval = tools[-1]["approval"]
    plan = approval["preview"]["plan"]
    assert [b["title"] for b in plan["blocks"]] == ["Proposal", "Email"]
    assert plan["blocks"][0]["task"] == "Write proposal"

    # Nothing is on the calendar until approved.
    start, end = f"{day}T00:00:00Z", f"{day + timedelta(days=1)}T00:00:00Z"
    occ = (await authed.get(f"{API}/calendar/occurrences?start={start}&end={end}")).json()
    assert [o["title"] for o in occ] == ["Client call"]

    r = await authed.post(f"{API}/approvals/{approval['id']}/approve")
    assert r.json()["status"] == "executed", r.text
    occ = (await authed.get(f"{API}/calendar/occurrences?start={start}&end={end}")).json()
    assert [o["title"] for o in occ] == ["Proposal", "Email", "Client call"]
    assert {o["color"] for o in occ if o["title"] != "Client call"} == {"violet"}


async def test_weekly_review_tool(authed, fake):
    await setup_user(authed)
    t = (await authed.post(f"{API}/tasks", json={"title": "Ship it"})).json()
    await authed.post(f"{API}/tasks/{t['id']}/complete")
    provider = fake(Turn("", [("get_weekly_review", {})]), Turn("Good week."))
    conv = await new_conversation(authed)
    await chat(authed, conv, "summarise my week")
    data = provider.last_tool_results()[0]["content"]
    assert data["tasks"]["completed_count"] == 1
    assert data["tasks"]["completed"][0]["title"] == "Ship it"


# ── memory ──────────────────────────────────────────────────────────────────────


async def test_memory_saved_and_retrieved_in_context(authed, fake):
    await setup_user(authed, "ask")
    provider = fake(
        Turn(
            "",
            [
                (
                    "save_memory",
                    {
                        "content": "Akash is the design lead",
                        "kind": "person",
                        "user_requested": False,
                    },
                )
            ],
        ),
        Turn("I can remember that if you confirm it."),
        Turn("Akash is your design lead."),
    )
    conv = await new_conversation(authed)
    events = await chat(authed, conv, "Akash leads design btw")
    # A suggestion changes nothing the assistant uses, so it needs no approval card.
    assert of(events, "tool")[0]["execution"]["status"] == "succeeded"
    memories = (await authed.get(f"{API}/memories")).json()
    assert memories["proposed_count"] == 1
    mem = memories["items"][0]
    assert mem["status"] == "proposed" and mem["source"] == "assistant"

    # Proposed memories are not used...
    await chat(authed, conv, "who is Akash?")
    assert "Akash" not in (provider.seen[-1][-1].context or "")
    # ...until confirmed.
    await authed.post(f"{API}/memories/{mem['id']}/confirm")
    provider.steps.append(Turn("Akash is your design lead."))
    await chat(authed, conv, "remind me who Akash is")
    assert "Akash is the design lead" in provider.seen[-1][-1].context


async def test_memory_api_and_isolation(app, authed):
    r = await authed.post(
        f"{API}/memories", json={"content": "  Prefers  mornings ", "kind": "preference"}
    )
    assert r.status_code == 201
    mem = r.json()
    assert mem["content"] == "Prefers mornings" and mem["status"] == "active"
    dup = await authed.post(f"{API}/memories", json={"content": "prefers mornings"})
    assert dup.json()["id"] == mem["id"]
    assert len((await authed.get(f"{API}/memories?q=mornings")).json()["items"]) == 1
    r = await authed.patch(
        f"{API}/memories/{mem['id']}", json={"content": "Prefers early mornings"}
    )
    assert r.json()["content"] == "Prefers early mornings"

    async with make_client(app) as other:
        await signup(other, "eve@example.com")
        assert (await other.get(f"{API}/memories")).json()["items"] == []
        assert (await other.delete(f"{API}/memories/{mem['id']}")).status_code == 404

    assert (await authed.delete(f"{API}/memories/{mem['id']}")).status_code == 204
    assert (await authed.get(f"{API}/memories")).json()["items"] == []


# ── conversations ───────────────────────────────────────────────────────────────


async def test_conversation_isolation_and_search(app, authed, fake):
    await setup_user(authed)
    fake(Turn("Sure, quarterly numbers coming up."))
    conv = await new_conversation(authed)
    await chat(authed, conv, "Talk about quarterly planning")
    found = (await authed.get(f"{API}/assistant/conversations?q=quarterly")).json()
    assert [c["id"] for c in found] == [conv]
    assert (await authed.get(f"{API}/assistant/conversations?q=zebra")).json() == []

    async with make_client(app) as other:
        await signup(other, "eve@example.com")
        assert (await other.get(f"{API}/assistant/conversations/{conv}")).status_code == 404
        r = await other.post(
            f"{API}/assistant/conversations/{conv}/messages", json={"content": "hi"}
        )
        assert r.status_code == 404

    r = await authed.patch(f"{API}/assistant/conversations/{conv}", json={"title": "Q planning"})
    assert r.json()["title"] == "Q planning"
    assert (await authed.delete(f"{API}/assistant/conversations/{conv}")).status_code == 204
    assert (await authed.get(f"{API}/assistant/conversations")).json() == []


async def test_history_is_append_only_across_turns(authed, fake):
    await setup_user(authed)
    provider = fake(
        Turn("", [("get_today_overview", {})]),
        Turn("Your day is clear."),
        Turn("You're welcome."),
    )
    conv = await new_conversation(authed)
    await chat(authed, conv, "what's on today?")
    await chat(authed, conv, "thanks")
    first, last = provider.seen[1], provider.seen[2]
    # Everything sent earlier is sent again, unchanged and in the same order.
    assert last[: len(first)] == first
    assert [m.role for m in last] == ["user", "assistant", "tool", "assistant", "user"]


async def test_briefing_uses_provider_and_caches(authed, fake):
    await setup_user(authed)
    await authed.post(
        f"{API}/tasks", json={"title": "Pay rent", "due_date": datetime.now(UTC).date().isoformat()}
    )
    provider = fake(Turn("Pay rent is due today."), Turn("Fresh briefing."))
    first = (await authed.get(f"{API}/assistant/briefing")).json()
    assert first == {**first, "text": "Pay rent is due today.", "cached": False}
    assert "Pay rent" in provider.seen[0][0].text
    second = (await authed.get(f"{API}/assistant/briefing")).json()
    assert second["cached"] is True and second["text"] == first["text"]
    third = (await authed.get(f"{API}/assistant/briefing?refresh=true")).json()
    assert third["text"] == "Fresh briefing."
