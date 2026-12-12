from tests.conftest import make_client, signup
from tests.helpers import iso, local_today


async def test_goal_progress_from_milestones_and_tasks(authed):
    g = (
        await authed.post(
            "/api/v1/goals",
            json={
                "title": "Learn ML",
                "milestones": [{"title": "Linear algebra"}, {"title": "First model"}],
            },
        )
    ).json()
    assert g["progress"] == 0 and g["progress_source"] == "items"
    ms = g["milestones"][0]["id"]
    g = (await authed.patch(f"/api/v1/goals/{g['id']}/milestones/{ms}", json={"done": True})).json()
    assert g["progress"] == 50

    t1 = (await authed.post("/api/v1/tasks", json={"title": "Course", "goal_id": g["id"]})).json()
    await authed.post("/api/v1/tasks", json={"title": "Book", "goal_id": g["id"]})
    await authed.post(f"/api/v1/tasks/{t1['id']}/complete")
    g = (await authed.get(f"/api/v1/goals/{g['id']}")).json()
    assert (g["tasks_total"], g["tasks_done"], g["progress"]) == (2, 1, 50)  # 2 of 4 items

    g = (await authed.patch(f"/api/v1/goals/{g['id']}", json={"status": "completed"})).json()
    assert g["progress"] == 100 and g["completed_at"]


async def test_manual_progress_when_no_items(authed):
    g = (await authed.post("/api/v1/goals", json={"title": "Run a marathon"})).json()
    g = (await authed.patch(f"/api/v1/goals/{g['id']}", json={"manual_progress": 30})).json()
    assert g["progress"] == 30 and g["progress_source"] == "manual"
    assert (
        await authed.patch(f"/api/v1/goals/{g['id']}", json={"manual_progress": 130})
    ).status_code == 422


async def test_deleting_goal_unlinks_tasks(authed):
    g = (await authed.post("/api/v1/goals", json={"title": "G"})).json()
    t = (await authed.post("/api/v1/tasks", json={"title": "T", "goal_id": g["id"]})).json()
    await authed.delete(f"/api/v1/goals/{g['id']}")
    assert (await authed.get(f"/api/v1/tasks/{t['id']}")).json()["goal_id"] is None
    assert (await authed.get("/api/v1/goals")).json() == []


async def test_cannot_link_another_users_goal(authed, app):
    async with make_client(app) as other:
        await signup(other, email="eve@example.com")
        g = (await other.post("/api/v1/goals", json={"title": "Eve's"})).json()
    r = await authed.post("/api/v1/tasks", json={"title": "x", "goal_id": g["id"]})
    assert r.status_code == 404
    r = await authed.post("/api/v1/habits", json={"title": "x", "goal_id": g["id"]})
    assert r.status_code == 404
    assert (await authed.get(f"/api/v1/goals/{g['id']}")).status_code == 404


async def test_daily_habit_logs_and_streak(authed):
    today = local_today("UTC")
    h = (
        await authed.post("/api/v1/habits", json={"title": "Meditate", "target_per_period": 5})
    ).json()
    assert h["target_per_period"] == 1  # daily habits are once a day
    for offset in (-2, -1, 0):
        r = await authed.put(f"/api/v1/habits/{h['id']}/logs/{iso(today, offset)}")
        assert r.status_code == 200
    again = (await authed.put(f"/api/v1/habits/{h['id']}/logs/{iso(today)}")).json()  # idempotent
    assert again["streak"] == 3 and again["done_today"] and len(again["history"]) == 3
    r = (await authed.delete(f"/api/v1/habits/{h['id']}/logs/{iso(today, -1)}")).json()
    assert r["streak"] == 1 and r["best_streak"] == 1
    assert (await authed.put(f"/api/v1/habits/{h['id']}/logs/{iso(today, 1)}")).status_code == 400


async def test_weekly_habit(authed):
    today = local_today("UTC")
    h = (
        await authed.post(
            "/api/v1/habits", json={"title": "Gym", "frequency": "weekly", "target_per_period": 3}
        )
    ).json()
    r = (await authed.put(f"/api/v1/habits/{h['id']}/logs/{iso(today)}")).json()
    assert r["period_count"] == 1 and r["streak"] == 0


async def test_archive_habit(authed):
    h = (await authed.post("/api/v1/habits", json={"title": "Read"})).json()
    await authed.patch(f"/api/v1/habits/{h['id']}", json={"archived": True})
    assert (await authed.get("/api/v1/habits")).json() == []
    assert len((await authed.get("/api/v1/habits", params={"include_archived": True})).json()) == 1
