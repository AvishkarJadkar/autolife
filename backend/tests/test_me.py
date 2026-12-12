from tests.conftest import PASSWORD, make_client


async def test_update_profile(authed):
    r = await authed.patch(
        "/api/v1/me/profile",
        json={
            "display_name": "Ada Lovelace",
            "timezone": "Europe/London",
            "lifestyle": "founder",
            "focus_areas": ["work", "fitness"],
            "work_start": "09:00",
            "work_end": "17:30",
        },
    )
    assert r.status_code == 200, r.text
    p = r.json()["profile"]
    assert p["display_name"] == "Ada Lovelace"
    assert p["timezone"] == "Europe/London"
    assert p["focus_areas"] == ["work", "fitness"]
    assert p["work_start"] == "09:00:00"


async def test_profile_validation(authed):
    assert (
        await authed.patch("/api/v1/me/profile", json={"timezone": "Nowhere/City"})
    ).status_code == 422
    assert (
        await authed.patch("/api/v1/me/profile", json={"lifestyle": "pirate"})
    ).status_code == 422
    # end before start, split across two requests, is caught by the service
    await authed.patch("/api/v1/me/profile", json={"work_start": "10:00"})
    r = await authed.patch("/api/v1/me/profile", json={"work_end": "09:00"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_hours"


async def test_null_does_not_blank_required_fields(authed):
    r = await authed.patch("/api/v1/me/profile", json={"display_name": None, "lifestyle": None})
    assert r.status_code == 200
    assert r.json()["profile"]["display_name"] == "Ada"


async def test_update_preferences(authed):
    r = await authed.patch(
        "/api/v1/me/preferences", json={"theme": "dark", "time_format": "12h", "week_starts_on": 6}
    )
    assert r.status_code == 200
    prefs = r.json()["preferences"]
    assert prefs["theme"] == "dark"
    assert prefs["time_format"] == "12h"
    assert prefs["week_starts_on"] == 6
    assert (await authed.patch("/api/v1/me/preferences", json={"theme": "neon"})).status_code == 422


async def test_complete_onboarding_is_idempotent(authed):
    first = (await authed.post("/api/v1/me/onboarding/complete")).json()["onboarding_completed_at"]
    second = (await authed.post("/api/v1/me/onboarding/complete")).json()["onboarding_completed_at"]
    assert first is not None and first == second


async def test_activity_log_records_security_events(authed):
    await authed.patch("/api/v1/me/preferences", json={"theme": "light"})
    actions = [a["action"] for a in (await authed.get("/api/v1/me/activity")).json()]
    assert "auth.signup" in actions
    assert "preferences.updated" in actions


async def test_delete_account_requires_password_and_confirmation(authed, app):
    r = await authed.request("DELETE", "/api/v1/me", json={"password": PASSWORD, "confirm": "no"})
    assert r.status_code == 400
    r = await authed.request(
        "DELETE", "/api/v1/me", json={"password": "wrong", "confirm": "DELETE"}
    )
    assert r.status_code == 401

    r = await authed.request(
        "DELETE", "/api/v1/me", json={"password": PASSWORD, "confirm": "DELETE"}
    )
    assert r.status_code == 200
    assert (await authed.get("/api/v1/auth/me")).status_code == 401

    async with make_client(app) as c:
        r = await c.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
        )
        assert r.status_code == 401


async def test_health(client):
    r = await client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["checks"] == {"database": "ok", "redis": "ok"}


async def test_activity_security_scope(authed):
    await authed.post("/api/v1/tasks", json={"title": "not a security event"})
    all_actions = [a["action"] for a in (await authed.get("/api/v1/me/activity")).json()]
    security = [
        a["action"] for a in (await authed.get("/api/v1/me/activity?scope=security")).json()
    ]
    assert "task.created" in all_actions
    assert security and all(a.startswith("auth.") for a in security)
