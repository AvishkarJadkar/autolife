from tests.conftest import make_client, signup
from tests.helpers import iso, local_today


async def make(client, **body):
    r = await client.post("/api/v1/journal", json={"content": "Today was good.", **body})
    assert r.status_code == 201, r.text
    return r.json()


async def test_create_defaults_to_local_today(authed):
    await authed.patch("/api/v1/me/profile", json={"timezone": "Pacific/Auckland"})
    e = await make(authed, title=" Morning ", tags=["Work", "work"], mood=4)
    assert e["entry_date"] == iso(local_today("Pacific/Auckland"))
    assert e["title"] == "Morning" and e["tags"] == ["work"] and e["mood"] == 4


async def test_validation(authed):
    assert (await authed.post("/api/v1/journal", json={"content": "  "})).status_code == 400
    r = await authed.post("/api/v1/journal", json={"content": "x", "mood": 6})
    assert r.status_code == 422
    r = await authed.post(
        "/api/v1/journal", json={"content": "x", "entry_date": iso(local_today("UTC"), 2)}
    )
    assert r.status_code == 400


async def test_search_and_filters(authed):
    today = local_today("UTC")
    await make(authed, content="Went hiking in the mountains", tags=["outdoors"])
    await make(authed, content="Read a book about **machine learning**", entry_date=iso(today, -3))
    await make(authed, title="Gratitude", content="Family dinner", entry_date=iso(today, -10))

    async def contents(**params):
        r = await authed.get("/api/v1/journal", params=params)
        return [e["content"][:12] for e in r.json()["items"]]

    assert await contents(q="hiking") == ["Went hiking "]
    assert await contents(q="learn") == ["Read a book "]
    assert await contents(q="gratitude") == ["Family dinne"]
    assert await contents(tag="outdoors") == ["Went hiking "]
    assert await contents(date_from=iso(today, -5)) == ["Went hiking ", "Read a book "]
    assert (await authed.get("/api/v1/journal/tags")).json() == ["outdoors"]


async def test_update_delete(authed):
    e = await make(authed)
    r = await authed.patch(f"/api/v1/journal/{e['id']}", json={"content": "Edited", "mood": None})
    assert r.json()["content"] == "Edited" and r.json()["mood"] is None
    assert (
        await authed.patch(f"/api/v1/journal/{e['id']}", json={"content": ""})
    ).status_code == 400
    assert (await authed.delete(f"/api/v1/journal/{e['id']}")).status_code == 200
    assert (await authed.get(f"/api/v1/journal/{e['id']}")).status_code == 404


async def test_stats(authed):
    today = local_today("UTC")
    await make(authed, mood=2)
    await make(authed, mood=4)
    await make(authed, entry_date=iso(today, -1), mood=5)
    await make(authed, entry_date=iso(today, -3))
    stats = (await authed.get("/api/v1/journal/stats")).json()
    assert stats["total_entries"] == 4 and stats["streak_days"] == 2
    assert stats["mood_by_day"] == [
        {"date": iso(today, -1), "mood": 5.0, "entries": 1},
        {"date": iso(today), "mood": 3.0, "entries": 2},
    ]


async def test_isolated(authed, app):
    e = await make(authed, content="secret thoughts")
    async with make_client(app) as other:
        await signup(other, email="eve@example.com")
        assert (await other.get(f"/api/v1/journal/{e['id']}")).status_code == 404
        assert (await other.get("/api/v1/journal", params={"q": "secret"})).json()["total"] == 0
