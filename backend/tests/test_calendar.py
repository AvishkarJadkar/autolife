from datetime import UTC, date, datetime, timedelta

from app.db.session import session_scope
from app.services.reminders import dispatch_due_reminders
from tests.conftest import make_client, signup


def iso(dt: datetime) -> str:
    return dt.isoformat()


def p(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


async def make(client, start: datetime, minutes: int = 60, **body):
    r = await client.post(
        "/api/v1/calendar/events",
        json={
            "title": "Meeting",
            "start_at": iso(start),
            "end_at": iso(start + timedelta(minutes=minutes)),
            **body,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def occ(client, start: datetime, end: datetime):
    r = await client.get(
        "/api/v1/calendar/occurrences", params={"start": iso(start), "end": iso(end)}
    )
    assert r.status_code == 200, r.text
    return r.json()


async def test_single_event_in_range(authed):
    s = datetime(2030, 5, 1, 10, tzinfo=UTC)
    e = (await make(authed, s, location="Room 4"))["event"]
    assert e["timezone"] == "UTC" and e["color"] == "default"
    found = await occ(authed, datetime(2030, 5, 1, tzinfo=UTC), datetime(2030, 5, 2, tzinfo=UTC))
    assert [(o["title"], p(o["start"])) for o in found] == [("Meeting", s)]
    assert (
        await occ(authed, datetime(2030, 5, 2, tzinfo=UTC), datetime(2030, 5, 3, tzinfo=UTC)) == []
    )
    # An event spanning the range start is still included
    found = await occ(authed, s + timedelta(minutes=30), s + timedelta(hours=3))
    assert len(found) == 1


async def test_validation(authed):
    s = datetime(2030, 5, 1, 10, tzinfo=UTC)
    r = await authed.post(
        "/api/v1/calendar/events", json={"title": "x", "start_at": iso(s), "end_at": iso(s)}
    )
    assert r.status_code == 422
    r = await authed.get(
        "/api/v1/calendar/occurrences",
        params={"start": iso(s), "end": iso(s + timedelta(days=200))},
    )
    assert r.status_code == 400
    e = (await make(authed, s))["event"]
    r = await authed.patch(
        f"/api/v1/calendar/events/{e['id']}", json={"end_at": iso(s - timedelta(hours=1))}
    )
    assert r.status_code == 400


async def test_recurring_weekly_expansion_and_exclusion(authed):
    await authed.patch("/api/v1/me/profile", json={"timezone": "Europe/London"})
    # Mondays 09:00 London. 2030-03-25 is the Monday before... BST starts 2030-03-31.
    s = datetime(2030, 3, 18, 9, tzinfo=UTC)  # 09:00 GMT
    e = (await make(authed, s, recurrence_rule="FREQ=WEEKLY;BYDAY=MO;COUNT=4"))["event"]
    found = await occ(authed, datetime(2030, 3, 1, tzinfo=UTC), datetime(2030, 5, 1, tzinfo=UTC))
    starts = [p(o["start"]) for o in found]
    assert starts == [
        datetime(2030, 3, 18, 9, tzinfo=UTC),
        datetime(2030, 3, 25, 9, tzinfo=UTC),
        datetime(2030, 4, 1, 8, tzinfo=UTC),  # still 09:00 local after BST starts
        datetime(2030, 4, 8, 8, tzinfo=UTC),
    ]
    assert all(o["is_recurring"] for o in found)

    r = await authed.post(
        f"/api/v1/calendar/events/{e['id']}/exclude", json={"occurrence_start": iso(starts[1])}
    )
    assert r.status_code == 200
    found = await occ(authed, datetime(2030, 3, 1, tzinfo=UTC), datetime(2030, 5, 1, tzinfo=UTC))
    assert len(found) == 3 and starts[1] not in [p(o["start"]) for o in found]
    bad = await authed.post(
        f"/api/v1/calendar/events/{e['id']}/exclude",
        json={"occurrence_start": iso(starts[0] + timedelta(minutes=1))},
    )
    assert bad.status_code == 404


async def test_conflicts(authed):
    s = datetime(2030, 6, 3, 14, tzinfo=UTC)
    first = (await make(authed, s, title="Standup"))["event"]
    saved = await make(authed, s + timedelta(minutes=30), title="Overlap")
    assert [c["title"] for c in saved["conflicts"]] == ["Standup"]
    adjacent = await make(authed, s + timedelta(hours=2), title="Later")
    assert adjacent["conflicts"] == []
    await make(
        authed, datetime(2030, 6, 3, tzinfo=UTC), minutes=24 * 60, title="Holiday", all_day=True
    )
    r = await authed.post(
        "/api/v1/calendar/conflicts",
        json={
            "start_at": iso(s + timedelta(minutes=40)),
            "end_at": iso(s + timedelta(minutes=50)),
            "exclude_event_id": first["id"],
        },
    )
    assert [c["title"] for c in r.json()] == ["Overlap"]  # all-day events don't block time


async def test_free_slots_respect_working_hours(authed):
    await authed.patch(
        "/api/v1/me/profile",
        json={"timezone": "Asia/Kolkata", "work_start": "09:00", "work_end": "13:00"},
    )
    day = date(2030, 7, 1)
    # 10:00–11:00 IST = 04:30–05:30 UTC
    await make(authed, datetime(2030, 7, 1, 4, 30, tzinfo=UTC))
    r = await authed.get(
        "/api/v1/calendar/free-slots", params={"date": day.isoformat(), "min_minutes": 30}
    )
    body = r.json()
    assert p(body["window_start"]) == datetime(2030, 7, 1, 3, 30, tzinfo=UTC)
    slots = [(p(s["start"]), s["minutes"]) for s in body["slots"]]
    assert slots == [
        (datetime(2030, 7, 1, 3, 30, tzinfo=UTC), 60),
        (datetime(2030, 7, 1, 5, 30, tzinfo=UTC), 120),
    ]
    r = await authed.get(
        "/api/v1/calendar/free-slots", params={"date": day.isoformat(), "min_minutes": 90}
    )
    assert [s["minutes"] for s in r.json()["slots"]] == [120]


async def _dispatch(now):
    async with session_scope(system=True) as db:
        return await dispatch_due_reminders(db, now=now)


async def test_event_reminder_fires_before_start(authed):
    s = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=2)
    e = (await make(authed, s, remind_minutes_before=15, location="Zoom"))["event"]
    assert await _dispatch(s - timedelta(minutes=16)) == []
    fired = await _dispatch(s - timedelta(minutes=15))
    assert (
        len(fired) == 1
        and fired[0][1].type == "event"
        and fired[0][1].body == "Starts in 15 min · Zoom"
    )
    assert fired[0][1].link == f"/calendar?event={e['id']}"


async def test_recurring_event_reminder_skips_excluded_occurrence(authed):
    s = datetime(2030, 1, 7, 9, tzinfo=UTC)
    e = (await make(authed, s, recurrence_rule="FREQ=DAILY", remind_minutes_before=10))["event"]
    second = s + timedelta(days=1)
    await authed.post(
        f"/api/v1/calendar/events/{e['id']}/exclude", json={"occurrence_start": iso(second)}
    )
    assert len(await _dispatch(s - timedelta(minutes=10))) == 1
    assert await _dispatch(second - timedelta(minutes=10)) == []  # excluded
    assert len(await _dispatch(second + timedelta(days=1) - timedelta(minutes=10))) == 1


async def test_deleting_event_removes_its_reminder(authed):
    s = datetime.now(UTC) + timedelta(hours=1)
    e = (await make(authed, s, remind_minutes_before=5))["event"]
    await authed.delete(f"/api/v1/calendar/events/{e['id']}")
    assert await _dispatch(s) == []
    assert (await authed.get(f"/api/v1/calendar/events/{e['id']}")).status_code == 404


async def test_updating_time_moves_reminder(authed):
    s = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=1)
    e = (await make(authed, s, remind_minutes_before=5))["event"]
    later = s + timedelta(hours=3)
    r = await authed.patch(
        f"/api/v1/calendar/events/{e['id']}",
        json={"start_at": iso(later), "end_at": iso(later + timedelta(hours=1))},
    )
    assert r.status_code == 200
    assert await _dispatch(s) == []
    assert len(await _dispatch(later - timedelta(minutes=5))) == 1


async def test_events_isolated(authed, app):
    s = datetime(2030, 5, 1, 10, tzinfo=UTC)
    e = (await make(authed, s))["event"]
    async with make_client(app) as other:
        await signup(other, email="eve@example.com")
        assert (await other.get(f"/api/v1/calendar/events/{e['id']}")).status_code == 404
        assert (await other.delete(f"/api/v1/calendar/events/{e['id']}")).status_code == 404
        assert await occ(other, s - timedelta(days=1), s + timedelta(days=1)) == []


async def test_event_reminder_cannot_be_rescheduled_directly(authed):
    s = datetime.now(UTC) + timedelta(hours=3)
    await make(authed, s, remind_minutes_before=10)
    [r] = (await authed.get("/api/v1/reminders")).json()
    assert r["event_id"]
    res = await authed.patch(f"/api/v1/reminders/{r['id']}", json={"remind_at": iso(s)})
    assert res.status_code == 400 and res.json()["error"]["code"] == "managed_by_event"
    assert (
        await authed.patch(f"/api/v1/reminders/{r['id']}", json={"notes": "bring laptop"})
    ).status_code == 200
