from datetime import UTC, datetime, timedelta

from app.db.session import session_scope
from app.services.reminders import dispatch_due_reminders
from tests.conftest import make_client, signup


def at(dt: datetime) -> str:
    return dt.isoformat()


def parse(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


async def dispatch(now: datetime):
    async with session_scope(system=True) as db:
        return await dispatch_due_reminders(db, now=now)


async def make(client, **body):
    r = await client.post("/api/v1/reminders", json={"title": "Ping", **body})
    assert r.status_code == 201, r.text
    return r.json()


async def test_one_time_reminder_fires_once(authed):
    when = datetime.now(UTC) + timedelta(hours=1)
    r = await make(authed, remind_at=at(when), notes="bring docs")
    assert r["status"] == "active" and parse(r["next_fire_at"]) == when.replace(
        microsecond=when.microsecond
    )

    assert await dispatch(when - timedelta(seconds=1)) == []
    fired = await dispatch(when + timedelta(seconds=5))
    assert len(fired) == 1 and fired[0][1].title == "Ping" and fired[0][1].body == "bring docs"
    assert await dispatch(when + timedelta(minutes=5)) == []

    got = (await authed.get(f"/api/v1/reminders/{r['id']}")).json()
    assert got["status"] == "fired" and got["next_fire_at"] is None and got["fire_count"] == 1
    attention = (await authed.get("/api/v1/reminders", params={"view": "attention"})).json()
    assert [x["id"] for x in attention] == [r["id"]]

    notes = (await authed.get("/api/v1/notifications")).json()
    assert notes["unread_count"] == 1 and notes["items"][0]["reminder_id"] == r["id"]


async def test_past_one_time_reminder_rejected(authed):
    r = await authed.post(
        "/api/v1/reminders",
        json={"title": "x", "remind_at": at(datetime.now(UTC) - timedelta(hours=1))},
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "reminder_in_past"
    r = await authed.post(
        "/api/v1/reminders", json={"title": "x", "remind_at": "2030-01-01T09:00:00"}
    )
    assert r.status_code == 422  # naive datetimes are ambiguous


async def test_recurring_reminder_advances_in_local_time(authed):
    await authed.patch("/api/v1/me/profile", json={"timezone": "America/New_York"})
    # 09:00 New York on 2030-03-08 (EST, UTC-5); DST starts 2030-03-10.
    start = datetime(2030, 3, 8, 14, 0, tzinfo=UTC)
    r = await make(authed, remind_at=at(start), recurrence_rule="FREQ=DAILY")
    assert r["timezone"] == "America/New_York"
    await dispatch(start + timedelta(seconds=1))
    got = (await authed.get(f"/api/v1/reminders/{r['id']}")).json()
    assert got["status"] == "active" and parse(got["next_fire_at"]) == datetime(
        2030, 3, 9, 14, tzinfo=UTC
    )
    await dispatch(datetime(2030, 3, 9, 14, 0, 1, tzinfo=UTC))
    got = (await authed.get(f"/api/v1/reminders/{r['id']}")).json()
    # After DST starts, 09:00 local is 13:00 UTC.
    assert parse(got["next_fire_at"]) == datetime(2030, 3, 10, 13, tzinfo=UTC)


async def test_missed_occurrences_fire_once_and_are_marked_late(authed):
    start = datetime(2030, 1, 1, 9, tzinfo=UTC)
    r = await make(authed, remind_at=at(start), recurrence_rule="FREQ=DAILY")
    fired = await dispatch(datetime(2030, 1, 4, 12, tzinfo=UTC))  # worker was down for 3 days
    assert len(fired) == 1 and fired[0][1].data["late"] is True
    got = (await authed.get(f"/api/v1/reminders/{r['id']}")).json()
    assert parse(got["next_fire_at"]) == datetime(2030, 1, 5, 9, tzinfo=UTC)


async def test_snooze_and_complete(authed):
    when = datetime.now(UTC) + timedelta(minutes=30)
    r = await make(authed, remind_at=at(when))
    await dispatch(when + timedelta(seconds=1))
    s = (await authed.post(f"/api/v1/reminders/{r['id']}/snooze", json={"minutes": 10})).json()
    assert s["status"] == "active" and s["snoozed_until"]
    snooze_at = parse(s["next_fire_at"])
    assert timedelta(minutes=9) < snooze_at - datetime.now(UTC) <= timedelta(minutes=10)
    assert len(await dispatch(snooze_at + timedelta(seconds=1))) == 1
    got = (await authed.get(f"/api/v1/reminders/{r['id']}")).json()
    assert got["status"] == "fired" and got["snoozed_until"] is None and got["fire_count"] == 2

    done = (await authed.post(f"/api/v1/reminders/{r['id']}/complete")).json()
    assert done["status"] == "completed"
    bad = await authed.post(f"/api/v1/reminders/{r['id']}/snooze", json={"minutes": 5})
    assert bad.status_code == 400


async def test_snooze_on_recurring_keeps_series(authed):
    start = datetime(2030, 1, 1, 9, tzinfo=UTC)
    r = await make(authed, remind_at=at(start), recurrence_rule="FREQ=DAILY")
    await dispatch(start + timedelta(seconds=1))
    # Snooze for 2 days: the next daily occurrence (Jan 2 09:00) comes first and still fires.
    s = (
        await authed.post(
            f"/api/v1/reminders/{r['id']}/snooze",
            json={"until": at(datetime(2030, 1, 3, 12, tzinfo=UTC))},
        )
    ).json()
    assert parse(s["next_fire_at"]) == datetime(2030, 1, 2, 9, tzinfo=UTC)


async def test_completed_reminder_never_fires(authed):
    when = datetime.now(UTC) + timedelta(minutes=5)
    r = await make(authed, remind_at=at(when))
    await authed.post(f"/api/v1/reminders/{r['id']}/complete")
    assert await dispatch(when + timedelta(hours=1)) == []


async def test_reschedule_via_patch(authed):
    when = datetime.now(UTC) + timedelta(minutes=5)
    r = await make(authed, remind_at=at(when))
    later = when + timedelta(days=1)
    got = (await authed.patch(f"/api/v1/reminders/{r['id']}", json={"remind_at": at(later)})).json()
    assert parse(got["next_fire_at"]) == later
    assert await dispatch(when + timedelta(minutes=1)) == []


async def test_notifications_mark_read(authed):
    when = datetime.now(UTC) + timedelta(minutes=1)
    await make(authed, remind_at=at(when), title="A")
    await make(authed, remind_at=at(when), title="B")
    await dispatch(when + timedelta(seconds=1))
    items = (await authed.get("/api/v1/notifications")).json()["items"]
    assert (await authed.post(f"/api/v1/notifications/{items[0]['id']}/read")).status_code == 200
    assert (await authed.get("/api/v1/notifications")).json()["unread_count"] == 1
    await authed.post("/api/v1/notifications/read-all")
    assert (await authed.get("/api/v1/notifications")).json()["unread_count"] == 0


async def test_reminders_isolated(authed, app):
    r = await make(authed, remind_at=at(datetime.now(UTC) + timedelta(hours=1)))
    async with make_client(app) as other:
        await signup(other, email="eve@example.com")
        assert (await other.get(f"/api/v1/reminders/{r['id']}")).status_code == 404
        assert (await other.post(f"/api/v1/reminders/{r['id']}/complete")).status_code == 404
        assert (await other.get("/api/v1/reminders")).json() == []
        await dispatch(datetime.now(UTC) + timedelta(hours=2))
        assert (await other.get("/api/v1/notifications")).json()["unread_count"] == 0
    assert (await authed.get("/api/v1/notifications")).json()["unread_count"] == 1
