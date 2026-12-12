from tests.conftest import make_client, signup
from tests.helpers import iso, local_today

TZ = "Asia/Kolkata"


async def _tz(client):
    await client.patch("/api/v1/me/profile", json={"timezone": TZ})


async def create(client, **body):
    r = await client.post("/api/v1/tasks", json={"title": "Task", **body})
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_and_get_task(authed):
    t = await create(
        authed,
        title="  Write report ",
        description="Q4 numbers",
        priority="high",
        tags=["Work", "work", " Reports "],
        subtasks=["Outline", "Draft"],
    )
    assert t["title"] == "Write report"
    assert t["tags"] == ["work", "reports"]
    assert [s["title"] for s in t["subtasks"]] == ["Outline", "Draft"]
    assert t["status"] == "todo" and t["created_by"] == "user"
    got = (await authed.get(f"/api/v1/tasks/{t['id']}")).json()
    assert got["id"] == t["id"]


async def test_validation(authed):
    r = await authed.post("/api/v1/tasks", json={"title": "   "})
    assert r.status_code == 422
    r = await authed.post("/api/v1/tasks", json={"title": "x", "due_time": "10:00"})
    assert r.status_code == 422
    r = await authed.post("/api/v1/tasks", json={"title": "x", "recurrence_rule": "FREQ=DAILY"})
    assert r.status_code == 422
    r = await authed.post(
        "/api/v1/tasks",
        json={"title": "x", "due_date": "2027-01-01", "recurrence_rule": "FREQ=HOURLY"},
    )
    assert r.status_code == 422
    r = await authed.post("/api/v1/tasks", json={"title": "x", "priority": "urgent"})
    assert r.status_code == 422


async def test_views_use_user_timezone(authed):
    await _tz(authed)
    today = local_today(TZ)
    await create(authed, title="yesterday", due_date=iso(today, -1))
    await create(authed, title="today", due_date=iso(today))
    await create(authed, title="tomorrow", due_date=iso(today, 1))
    await create(authed, title="someday")
    done = await create(authed, title="finished", due_date=iso(today))
    await authed.post(f"/api/v1/tasks/{done['id']}/complete")

    async def titles(view):
        r = await authed.get("/api/v1/tasks", params={"view": view})
        return [t["title"] for t in r.json()["items"]]

    assert await titles("today") == ["yesterday", "today"]
    assert await titles("overdue") == ["yesterday"]
    assert await titles("upcoming") == ["tomorrow"]
    assert set(await titles("all")) == {"yesterday", "today", "tomorrow", "someday"}
    assert await titles("completed") == ["finished"]

    counts = (await authed.get("/api/v1/tasks/counts")).json()
    assert counts == {"today": 2, "overdue": 1, "upcoming": 1, "all": 4, "completed": 1}

    items = (await authed.get("/api/v1/tasks", params={"view": "today"})).json()["items"]
    assert [t["is_overdue"] for t in items] == [True, False]


async def test_priority_ordering_within_same_day(authed):
    today = local_today("UTC")
    await create(authed, title="low", priority="low", due_date=iso(today, 2))
    await create(authed, title="crit", priority="critical", due_date=iso(today, 2))
    await create(authed, title="med", due_date=iso(today, 2))
    r = await authed.get("/api/v1/tasks", params={"view": "upcoming"})
    assert [t["title"] for t in r.json()["items"]] == ["crit", "med", "low"]


async def test_search_and_filters(authed):
    await create(authed, title="Pay electricity bill", tags=["home"], category="Finance")
    await create(authed, title="Gym session", description="leg day", tags=["health"])
    await create(authed, title="Call mom", priority="high")

    async def titles(**params):
        r = await authed.get("/api/v1/tasks", params=params)
        return sorted(t["title"] for t in r.json()["items"])

    assert await titles(q="electricity") == ["Pay electricity bill"]
    assert await titles(q="leg") == ["Gym session"]
    assert await titles(q="elec") == ["Pay electricity bill"]  # prefix via ILIKE
    assert await titles(q="100%") == []
    assert await titles(tag="health") == ["Gym session"]
    assert await titles(priority="high") == ["Call mom"]
    assert await titles(category="Finance") == ["Pay electricity bill"]
    facets = (await authed.get("/api/v1/tasks/facets")).json()
    assert facets == {"tags": ["health", "home"], "categories": ["Finance"]}


async def test_update_and_clear_fields(authed):
    t = await create(authed, due_date="2030-01-01", due_time="09:30", tags=["a"])
    r = await authed.patch(
        f"/api/v1/tasks/{t['id']}", json={"title": "Renamed", "due_time": None, "tags": None}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Renamed" and body["due_time"] is None and body["tags"] == []
    r = await authed.patch(f"/api/v1/tasks/{t['id']}", json={"due_date": None, "due_time": "10:00"})
    assert r.status_code == 400


async def test_complete_reopen_and_status_patch(authed):
    t = await create(authed)
    r = await authed.post(f"/api/v1/tasks/{t['id']}/complete")
    assert r.json()["task"]["status"] == "done" and r.json()["task"]["completed_at"]
    assert r.json()["next_task"] is None
    r = await authed.post(f"/api/v1/tasks/{t['id']}/reopen")
    assert r.json()["status"] == "todo" and r.json()["completed_at"] is None
    r = await authed.patch(f"/api/v1/tasks/{t['id']}", json={"status": "done"})
    assert r.json()["status"] == "done"


async def test_recurring_task_spawns_next_instance(authed):
    await _tz(authed)
    today = local_today(TZ)
    t = await create(
        authed,
        title="Water plants",
        due_date=iso(today),
        recurrence_rule="FREQ=DAILY",
        subtasks=["Balcony"],
    )
    await authed.patch(
        f"/api/v1/tasks/{t['id']}/subtasks/{t['subtasks'][0]['id']}", json={"done": True}
    )
    r = (await authed.post(f"/api/v1/tasks/{t['id']}/complete")).json()
    nxt = r["next_task"]
    assert nxt["due_date"] == iso(today, 1)
    assert nxt["series_id"] == t["id"] == r["task"]["series_id"]
    assert nxt["subtasks"][0]["title"] == "Balcony" and nxt["subtasks"][0]["completed_at"] is None
    # completing twice is idempotent and doesn't spawn again
    again = (await authed.post(f"/api/v1/tasks/{t['id']}/complete")).json()
    assert again["next_task"] is None


async def test_overdue_recurring_task_catches_up_to_today(authed):
    await _tz(authed)
    today = local_today(TZ)
    t = await create(authed, due_date=iso(today, -5), recurrence_rule="FREQ=DAILY")
    nxt = (await authed.post(f"/api/v1/tasks/{t['id']}/complete")).json()["next_task"]
    assert nxt["due_date"] == iso(today)


async def test_recurring_count_is_respected(authed):
    t = await create(authed, due_date="2030-01-01", recurrence_rule="FREQ=DAILY;COUNT=2")
    n1 = (await authed.post(f"/api/v1/tasks/{t['id']}/complete")).json()["next_task"]
    assert n1["due_date"] == "2030-01-02"
    n2 = (await authed.post(f"/api/v1/tasks/{n1['id']}/complete")).json()["next_task"]
    assert n2 is None


async def test_subtasks(authed):
    t = await create(authed)
    r = await authed.post(f"/api/v1/tasks/{t['id']}/subtasks", json={"title": "Step 1"})
    sid = r.json()["subtasks"][0]["id"]
    r = await authed.patch(
        f"/api/v1/tasks/{t['id']}/subtasks/{sid}", json={"done": True, "title": "Step one"}
    )
    assert (
        r.json()["subtasks"][0]["title"] == "Step one" and r.json()["subtasks"][0]["completed_at"]
    )
    r = await authed.delete(f"/api/v1/tasks/{t['id']}/subtasks/{sid}")
    assert r.json()["subtasks"] == []


async def test_delete_is_soft_and_hides_task(authed):
    t = await create(authed)
    assert (await authed.delete(f"/api/v1/tasks/{t['id']}")).status_code == 200
    assert (await authed.get(f"/api/v1/tasks/{t['id']}")).status_code == 404
    assert (await authed.get("/api/v1/tasks")).json()["total"] == 0


async def test_tasks_are_isolated_between_users(authed, app):
    t = await create(authed, title="private")
    async with make_client(app) as other:
        await signup(other, email="eve@example.com")
        assert (await other.get(f"/api/v1/tasks/{t['id']}")).status_code == 404
        assert (
            await other.patch(f"/api/v1/tasks/{t['id']}", json={"title": "x"})
        ).status_code == 404
        assert (await other.post(f"/api/v1/tasks/{t['id']}/complete")).status_code == 404
        assert (await other.delete(f"/api/v1/tasks/{t['id']}")).status_code == 404
        r = await other.post(f"/api/v1/tasks/{t['id']}/subtasks", json={"title": "x"})
        assert r.status_code == 404
        assert (await other.get("/api/v1/tasks")).json()["total"] == 0
    assert (await authed.get(f"/api/v1/tasks/{t['id']}")).json()["title"] == "private"


async def test_unauthenticated_cannot_list_tasks(client):
    assert (await client.get("/api/v1/tasks")).status_code == 401
