"""Data export: complete for the user, nothing from other users, no secrets."""

import io
import json
import zipfile

from tests.conftest import make_client, signup

API = "/api/v1"


async def test_export_contains_user_data_and_no_secrets(authed, app):
    await authed.post(f"{API}/tasks", json={"title": "Pay rent"})
    await authed.post(
        f"{API}/journal",
        json={"title": "First day", "content": "Felt good.", "entry_date": "2026-12-01", "mood": 4},
    )
    async with make_client(app) as other:
        await signup(other, "bob@example.com")
        await other.post(f"{API}/tasks", json={"title": "Bob's secret task"})

    r = await authed.get(f"{API}/me/export")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"]

    zf = zipfile.ZipFile(io.BytesIO(r.content))
    names = set(zf.namelist())
    assert {"manifest.json", "README.txt", "data/tasks.json", "data/users.json"} <= names
    assert "data/oauth_credentials.json" not in names

    tasks = json.loads(zf.read("data/tasks.json"))
    assert [t["title"] for t in tasks] == ["Pay rent"]
    assert "search_vector" not in tasks[0]

    users = json.loads(zf.read("data/users.json"))
    assert len(users) == 1 and users[0]["email"] == "ada@example.com"
    assert "password_hash" not in users[0]
    sessions = json.loads(zf.read("data/sessions.json"))
    assert sessions and all("token_hash" not in s for s in sessions)

    md = [n for n in names if n.startswith("journal/")]
    assert md == ["journal/2026-12-01-first-day.md"]
    assert "Mood: 4/5" in zf.read(md[0]).decode()

    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["tables"]["tasks"] == 1

    everything = b"".join(zf.read(n) for n in names)
    assert b"Bob's secret task" not in everything
    assert b"bob@example.com" not in everything

    log = (await authed.get(f"{API}/activity?category=security")).json()["items"]
    assert any(a["action"] == "account.exported" for a in log)


async def test_export_requires_sign_in(client):
    assert (await client.get(f"{API}/me/export")).status_code == 401
