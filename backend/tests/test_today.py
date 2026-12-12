from datetime import UTC, datetime, timedelta

from tests.helpers import iso, local_today


async def test_today_overview(authed):
    await authed.patch(
        "/api/v1/me/profile", json={"timezone": "UTC", "work_start": "00:00", "work_end": "23:59"}
    )
    today = local_today("UTC")
    await authed.post(
        "/api/v1/tasks", json={"title": "Due today", "due_date": iso(today), "priority": "high"}
    )
    await authed.post("/api/v1/tasks", json={"title": "Later", "due_date": iso(today, 3)})
    soon = datetime.now(UTC) + timedelta(hours=2)
    await authed.post("/api/v1/reminders", json={"title": "Call", "remind_at": soon.isoformat()})
    await authed.post("/api/v1/habits", json={"title": "Walk"})
    await authed.post("/api/v1/goals", json={"title": "Ship v1"})
    await authed.post("/api/v1/journal", json={"content": "hi"})

    body = (await authed.get("/api/v1/today")).json()
    assert body["date"] == iso(today)
    assert [t["title"] for t in body["tasks"]] == ["Due today"]
    assert body["task_counts"]["upcoming"] == 1
    assert [r["title"] for r in body["reminders"]] == ["Call"]
    assert [h["title"] for h in body["habits"]] == ["Walk"]
    assert [g["title"] for g in body["goals"]] == ["Ship v1"]
    assert body["journaled_today"] is True
    assert isinstance(body["free_minutes"], int)
