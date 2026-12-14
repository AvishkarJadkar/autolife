"""Per-tool permissions (Settings → Permissions) and the activity log."""

from datetime import UTC, datetime, timedelta

from tests.conftest import make_client, signup
from tests.fake_llm import Turn
from tests.test_assistant import chat, fake, new_conversation, of, setup_user  # noqa: F401

API = "/api/v1"


def has(d: dict, sub: dict) -> bool:
    return all(d.get(k) == v for k, v in sub.items())


async def perms(client) -> dict[str, dict]:
    r = await client.get(f"{API}/permissions")
    assert r.status_code == 200, r.text
    return {t["name"]: t for t in r.json()["tools"]}


async def set_mode(client, name: str, mode: str):
    return await client.put(f"{API}/permissions/tools/{name}", json={"mode": mode})


# ── listing and validation ──────────────────────────────────────────────────────


async def test_defaults_follow_risk_and_autonomy(authed):
    await setup_user(authed, "ask")
    tools = await perms(authed)
    assert has(tools["search_tasks"], {"risk": "read", "mode": "auto", "modes": ["auto", "off"]})
    assert tools["create_task"]["mode"] == "ask"
    assert tools["create_task"]["modes"] == ["auto", "ask", "off"]
    assert tools["delete_task"]["modes"] == ["ask", "off"]
    assert tools["send_email"]["mode"] == "ask"
    # Needs approval by design, whatever the global setting: never automatic.
    assert tools["propose_schedule"]["modes"] == ["ask", "off"]
    assert all(not t["custom"] for t in tools.values())
    assert tools["create_task"]["label"] == "Create tasks"

    await setup_user(authed, "auto_reversible")
    tools = await perms(authed)
    assert tools["create_task"]["mode"] == "auto"
    assert tools["delete_task"]["mode"] == "ask"


async def test_modes_outside_the_risk_are_refused(authed):
    r = await set_mode(authed, "delete_task", "auto")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "mode_not_allowed"
    r = await set_mode(authed, "search_tasks", "ask")
    assert r.status_code == 400
    assert (await set_mode(authed, "no_such_tool", "off")).status_code == 404
    # Automation-only actions aren't listed or settable here.
    assert (await set_mode(authed, "apply_goal_plan", "off")).status_code == 404


async def test_setting_back_to_default_and_reset(authed):
    await setup_user(authed, "ask")
    r = await set_mode(authed, "create_task", "auto")
    assert r.status_code == 200, r.text
    assert has(r.json()["tool"], {"mode": "auto", "custom": True})
    r = await set_mode(authed, "create_task", "ask")
    assert has(r.json()["tool"], {"mode": "ask", "custom": False})

    await set_mode(authed, "search_emails", "off")
    await set_mode(authed, "create_task", "auto")
    r = await authed.post(f"{API}/permissions/reset")
    assert all(not t["custom"] for t in r.json()["tools"])


# ── how the assistant obeys them ────────────────────────────────────────────────


async def test_per_tool_auto_overrides_global_ask(authed, fake):  # noqa: F811
    await setup_user(authed, "ask")
    await set_mode(authed, "create_task", "auto")
    fake(Turn("", [("create_task", {"title": "Buy milk"})]), Turn("Added."))
    events = await chat(authed, await new_conversation(authed), "add buy milk")
    assert of(events, "tool")[0]["execution"]["status"] == "succeeded"
    titles = [t["title"] for t in (await authed.get(f"{API}/tasks")).json()["items"]]
    assert titles == ["Buy milk"]


async def test_per_tool_ask_overrides_global_auto(authed, fake):  # noqa: F811
    await setup_user(authed, "auto_reversible")
    await set_mode(authed, "create_reminder", "ask")
    when = (datetime.now(UTC) + timedelta(days=1)).replace(tzinfo=None, microsecond=0)
    fake(
        Turn("", [("create_reminder", {"title": "Call mom", "remind_at": when.isoformat()})]),
        Turn("Waiting for you."),
    )
    events = await chat(authed, await new_conversation(authed), "remind me to call mom")
    assert of(events, "tool")[0]["execution"]["status"] == "approval_required"
    # A different reversible tool still follows the global setting.
    tools = await perms(authed)
    assert tools["create_task"]["mode"] == "auto"


async def test_turned_off_tool_is_refused_and_announced(authed, fake):  # noqa: F811
    await setup_user(authed, "auto_reversible")
    await set_mode(authed, "create_task", "off")
    provider = fake(Turn("", [("create_task", {"title": "Sneaky"})]), Turn("I can't do that."))
    events = await chat(authed, await new_conversation(authed), "add a task")
    execution = of(events, "tool")[0]["execution"]
    assert execution["status"] == "failed"
    assert "turned off" in provider.last_tool_results()[0]["content"]["error"]
    assert (await authed.get(f"{API}/tasks")).json()["items"] == []
    # The model is told up front which actions are off.
    first_user = next(m for m in provider.seen[0] if m.role == "user")
    assert "Create tasks" in first_user.text or "Create tasks" in str(first_user)


async def test_turning_off_withdraws_pending_approvals(authed, fake):  # noqa: F811
    await setup_user(authed, "auto_reversible")
    task = (await authed.post(f"{API}/tasks", json={"title": "Keep me"})).json()
    fake(Turn("", [("delete_task", {"task_id": task["id"]})]), Turn("Waiting."))
    events = await chat(authed, await new_conversation(authed), "delete it")
    approval = of(events, "tool")[0]["approval"]
    assert (await perms(authed))["delete_task"]["pending_approvals"] == 1

    r = await set_mode(authed, "delete_task", "off")
    assert r.json()["withdrawn"] == 1
    r = await authed.post(f"{API}/approvals/{approval['id']}/approve")
    assert r.status_code == 409
    assert (await authed.get(f"{API}/tasks/{task['id']}")).status_code == 200

    # The change is in the activity log.
    log = (await authed.get(f"{API}/activity?category=settings")).json()["items"]
    changed = [a for a in log if a["action"] == "permission.changed"]
    assert has(changed[0]["data"], {"tool": "delete_task", "from": "ask", "to": "off"})


async def test_automation_blocked_when_its_action_is_off(authed):
    await set_mode(authed, "create_calendar_event", "off")
    wfs = {w["kind"]: w for w in (await authed.get(f"{API}/automations")).json()}
    assert "Add events" in wfs["daily_planning"]["blocked_reason"]
    r = await authed.post(f"{API}/automations/daily_planning/run")
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "automation_blocked"
    await set_mode(authed, "create_calendar_event", "auto")
    wfs = {w["kind"]: w for w in (await authed.get(f"{API}/automations")).json()}
    assert wfs["daily_planning"]["blocked_reason"] is None


# ── activity log ────────────────────────────────────────────────────────────────


async def test_activity_filters_and_pages(authed, app):
    for i in range(5):
        await authed.post(f"{API}/tasks", json={"title": f"T{i}"})
    await authed.post(f"{API}/journal", json={"content": "A day", "entry_date": "2026-12-01"})

    tasks = (await authed.get(f"{API}/activity?category=tasks")).json()
    assert len(tasks["items"]) == 5
    assert all(a["action"].startswith("task.") for a in tasks["items"])

    page1 = (await authed.get(f"{API}/activity?category=tasks&limit=2")).json()
    page2 = (
        await authed.get(f"{API}/activity?category=tasks&limit=2&cursor={page1['next_cursor']}")
    ).json()
    page3 = (
        await authed.get(f"{API}/activity?category=tasks&limit=2&cursor={page2['next_cursor']}")
    ).json()
    ids = [a["id"] for p in (page1, page2, page3) for a in p["items"]]
    assert len(ids) == len(set(ids)) == 5
    assert page3["next_cursor"] is None

    assert (await authed.get(f"{API}/activity?actor=assistant")).json()["items"] == []
    assert (await authed.get(f"{API}/activity?cursor=bogus")).status_code == 400

    # Another user sees none of it.
    async with make_client(app) as other:
        await signup(other, "bob@example.com")
        assert (await other.get(f"{API}/activity?category=tasks")).json()["items"] == []
