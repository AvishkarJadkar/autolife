from httpx import ASGITransport, AsyncClient

from tests.conftest import PASSWORD, make_client, signup


async def test_signup_sets_session_and_returns_user(client):
    r = await signup(client, timezone="Asia/Kolkata")
    assert r.status_code == 201
    data = r.json()
    assert data["email"] == "ada@example.com"
    assert data["profile"]["timezone"] == "Asia/Kolkata"
    assert data["preferences"]["theme"] == "system"
    assert data["onboarding_completed_at"] is None
    assert "password_hash" not in data
    assert "autolife_session" in client.cookies

    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == data["id"]


async def test_signup_rejects_duplicate_email_case_insensitively(client, app):
    await signup(client)
    async with make_client(app) as other:
        r = await signup(other, email="ADA@example.com")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_taken"


async def test_signup_validates_input(client):
    r = await client.post(
        "/api/v1/auth/signup",
        json={"email": "nope", "password": "short", "display_name": " ", "timezone": "Mars/Base"},
    )
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert {"email", "password", "display_name", "timezone"} <= fields


async def test_login_and_logout(client, app):
    await signup(client)
    async with make_client(app) as fresh:
        bad = await fresh.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": "wrong-password"}
        )
        assert bad.status_code == 401
        assert bad.json()["error"]["code"] == "invalid_credentials"

        unknown = await fresh.post(
            "/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
        )
        assert unknown.status_code == 401

        ok = await fresh.post(
            "/api/v1/auth/login", json={"email": "Ada@Example.com", "password": PASSWORD}
        )
        assert ok.status_code == 200
        assert (await fresh.get("/api/v1/auth/me")).status_code == 200

        out = await fresh.post("/api/v1/auth/logout")
        assert out.status_code == 200
        assert (await fresh.get("/api/v1/auth/me")).status_code == 401


async def test_logged_out_token_cannot_be_reused(client, app):
    await signup(client)
    token = client.cookies["autolife_session"]
    await client.post("/api/v1/auth/logout")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as replay:
        replay.cookies.set("autolife_session", token)
        assert (await replay.get("/api/v1/auth/me")).status_code == 401


async def test_unauthenticated_requests_are_rejected(client):
    r = await client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"


async def test_csrf_required_for_mutations(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as raw:
        body = {"email": "x@example.com", "password": PASSWORD, "display_name": "X"}
        r = await raw.post("/api/v1/auth/signup", json=body)
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "csrf_failed"

        token = (await raw.get("/api/v1/auth/csrf")).json()["csrf_token"]
        mismatch = await raw.post(
            "/api/v1/auth/signup", json=body, headers={"X-CSRF-Token": token + "x"}
        )
        assert mismatch.status_code == 403

        ok = await raw.post("/api/v1/auth/signup", json=body, headers={"X-CSRF-Token": token})
        assert ok.status_code == 201


async def test_change_password_revokes_other_sessions(client, app):
    await signup(client)
    async with make_client(app) as second:
        await second.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
        )
        assert (await second.get("/api/v1/auth/me")).status_code == 200

        wrong = await client.post(
            "/api/v1/auth/change-password",
            json={"current_password": "nope", "new_password": "a-brand-new-password"},
        )
        assert wrong.status_code == 401

        r = await client.post(
            "/api/v1/auth/change-password",
            json={"current_password": PASSWORD, "new_password": "a-brand-new-password"},
        )
        assert r.status_code == 200
        assert (await client.get("/api/v1/auth/me")).status_code == 200
        assert (await second.get("/api/v1/auth/me")).status_code == 401

    async with make_client(app) as third:
        old = await third.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
        )
        assert old.status_code == 401
        new = await third.post(
            "/api/v1/auth/login",
            json={"email": "ada@example.com", "password": "a-brand-new-password"},
        )
        assert new.status_code == 200


async def test_list_and_revoke_sessions(client, app):
    await signup(client)
    async with make_client(app) as second:
        await second.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": PASSWORD}
        )
        sessions = (await client.get("/api/v1/auth/sessions")).json()
        assert len(sessions) == 2
        assert sum(s["current"] for s in sessions) == 1
        other = next(s for s in sessions if not s["current"])

        assert (await client.delete(f"/api/v1/auth/sessions/{other['id']}")).status_code == 200
        assert (await second.get("/api/v1/auth/me")).status_code == 401
        assert (await client.delete(f"/api/v1/auth/sessions/{other['id']}")).status_code == 404


async def test_users_cannot_revoke_each_others_sessions(client, app):
    await signup(client)
    async with make_client(app) as mallory:
        await signup(mallory, email="mallory@example.com")
        mallory_session = (await mallory.get("/api/v1/auth/sessions")).json()[0]["id"]
    r = await client.delete(f"/api/v1/auth/sessions/{mallory_session}")
    assert r.status_code == 404


async def test_login_is_rate_limited(app, settings):
    settings_limited = settings.model_copy(update={"rate_limit_auth_per_minute": 3})
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: settings_limited
    async with make_client(app) as c:
        codes = [
            (
                await c.post(
                    "/api/v1/auth/login", json={"email": "rl@example.com", "password": "whatever"}
                )
            ).status_code
            for _ in range(5)
        ]
    assert codes[:3] == [401, 401, 401]
    assert codes[3:] == [429, 429]


async def test_failed_login_is_recorded_in_audit_log(client, app):
    await signup(client)
    async with make_client(app) as attacker:
        r = await attacker.post(
            "/api/v1/auth/login", json={"email": "ada@example.com", "password": "not-the-password"}
        )
        assert r.status_code == 401
    actions = [a["action"] for a in (await client.get("/api/v1/me/activity")).json()]
    assert "auth.login_failed" in actions
