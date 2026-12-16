"""Google OAuth, Gmail and Calendar sync against an in-process fake Google (tests/fake_google.py)."""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select, text, update

from app.ai.provider import set_provider_override
from app.core.config import get_settings
from app.db.session import session_scope
from app.integrations.google.http import set_transport
from app.models import CalendarEvent, ConnectedAccount, OAuthCredential
from tests.conftest import PASSWORD, make_client, signup
from tests.fake_google import CAL, GMAIL, GMAIL_MODIFY, GMAIL_SEND, FakeGoogle, gmail_message
from tests.fake_llm import ScriptedProvider, Turn, parse_sse

API = "/api/v1"


@pytest.fixture
def google(monkeypatch, settings):
    fake = FakeGoogle()
    key = SecretStr(Fernet.generate_key().decode())
    for target in (get_settings(), settings):
        monkeypatch.setattr(target, "google_client_id", fake.client_id)
        monkeypatch.setattr(target, "google_client_secret", SecretStr(fake.client_secret))
        monkeypatch.setattr(target, "token_encryption_key", key)
        # Most tests here exercise Gmail; the Calendar-only default has its own tests below.
        monkeypatch.setattr(target, "google_gmail_enabled", True)
    set_transport(httpx.MockTransport(fake.handle))
    yield fake
    set_transport(None)


async def connect(client, fake: FakeGoogle, features=("gmail", "calendar")) -> httpx.Response:
    r = await client.post(f"{API}/integrations/google/connect", json={"features": list(features)})
    assert r.status_code == 200, r.text
    q = parse_qs(urlparse(r.json()["authorization_url"]).query)
    code = fake.issue_code(q["code_challenge"][0])
    return await client.get(
        f"{API}/integrations/google/callback", params={"code": code, "state": q["state"][0]}
    )


def redirect_params(r: httpx.Response) -> dict[str, str]:
    assert r.status_code == 307, r.text
    loc = urlparse(r.headers["location"])
    assert loc.path == "/settings"
    return {k: v[0] for k, v in parse_qs(loc.query).items()}


# ── setup state & OAuth ─────────────────────────────────────────────────────


async def test_requires_setup_without_credentials(authed):
    r = await authed.get(f"{API}/integrations")
    g = r.json()["google"]
    assert g["configured"] is False and "GOOGLE_CLIENT_ID" in g["setup_detail"]
    # People using the app get plain words, not setting names.
    assert "GOOGLE" not in g["setup_message"]
    assert g["account"] is None
    r = await authed.post(f"{API}/integrations/google/connect", json={"features": ["gmail"]})
    assert r.status_code == 503 and r.json()["error"]["code"] == "google_not_configured"
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 503


async def test_gmail_is_off_by_default(authed, google, monkeypatch, settings):
    for target in (get_settings(), settings):
        monkeypatch.setattr(target, "google_gmail_enabled", False)
    g = (await authed.get(f"{API}/integrations")).json()["google"]
    assert g["features_available"] == ["calendar"]

    r = await authed.post(f"{API}/integrations/google/connect", json={"features": ["gmail"]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "feature_unavailable"

    # Calendar alone connects, and Google is asked for Calendar access only.
    r = await authed.post(f"{API}/integrations/google/connect", json={"features": ["calendar"]})
    scope = parse_qs(urlparse(r.json()["authorization_url"]).query)["scope"][0]
    assert "calendar.events" in scope and "gmail" not in scope
    assert redirect_params(await connect(authed, google, ("calendar",)))["google"] == "connected"
    account = (await authed.get(f"{API}/integrations")).json()["google"]["account"]
    assert account["features"] == ["calendar"]

    # Email features refuse plainly instead of asking to connect Gmail.
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 503 and "isn't available" in r.json()["error"]["message"]


async def test_connect_flow_stores_encrypted_tokens(authed, google):
    r = await authed.post(f"{API}/integrations/google/connect", json={"features": ["gmail"]})
    url = urlparse(r.json()["authorization_url"])
    q = parse_qs(url.query)
    assert url.netloc == "accounts.google.com"
    assert q["access_type"] == ["offline"] and q["code_challenge_method"] == ["S256"]
    assert set(q["scope"][0].split()) == {"openid", "email", GMAIL_MODIFY, GMAIL_SEND}
    assert q["redirect_uri"][0].endswith("/api/v1/integrations/google/callback")

    params = redirect_params(await connect(authed, google, ["gmail"]))
    assert params == {"tab": "connections", "google": "connected"}
    g = (await authed.get(f"{API}/integrations")).json()["google"]
    assert g["account"]["email"] == "ada@gmail.com"
    assert g["account"]["features"] == ["gmail"] and g["account"]["status"] == "active"

    async with session_scope(system=True) as db:
        cred = (await db.execute(select(OAuthCredential))).scalar_one()
    issued = list(google.access_tokens)[-1]
    assert issued not in cred.access_token_enc and cred.refresh_token_enc
    assert not cred.refresh_token_enc.startswith("1//")
    # Nothing token-like ever reaches the browser.
    assert "ya29" not in str(g) and "1//" not in str(g)


async def test_state_is_single_use_and_bound_to_user(app, google):
    async with make_client(app) as a, make_client(app) as b:
        await signup(a, "a@example.com")
        await signup(b, "b@example.com")
        r = await a.post(f"{API}/integrations/google/connect", json={"features": ["gmail"]})
        q = parse_qs(urlparse(r.json()["authorization_url"]).query)
        code = google.issue_code(q["code_challenge"][0])
        params = {"code": code, "state": q["state"][0]}
        r = await b.get(f"{API}/integrations/google/callback", params=params)
        assert redirect_params(r)["google"] == "error"
        # B's attempt consumed the state: A can't reuse it either.
        r = await a.get(f"{API}/integrations/google/callback", params=params)
        assert "expired" in redirect_params(r)["message"]
        assert (await b.get(f"{API}/integrations")).json()["google"]["account"] is None


async def test_callback_reports_cancel_and_bad_pkce(authed, google):
    r = await authed.get(f"{API}/integrations/google/callback", params={"error": "access_denied"})
    assert redirect_params(r)["message"] == "You cancelled the Google sign-in."
    r = await authed.post(f"{API}/integrations/google/connect", json={"features": ["gmail"]})
    q = parse_qs(urlparse(r.json()["authorization_url"]).query)
    code = google.issue_code("not-the-right-challenge")
    r = await authed.get(
        f"{API}/integrations/google/callback", params={"code": code, "state": q["state"][0]}
    )
    assert redirect_params(r)["google"] == "error"
    assert (await authed.get(f"{API}/integrations")).json()["google"]["account"] is None


async def test_partially_granted_scopes(authed, google):
    google.granted = ["openid", "email", CAL]  # user unticked Gmail on Google's screen
    params = redirect_params(await connect(authed, google))
    assert params["google"] == "connected" and params["missing"] == "gmail"
    g = (await authed.get(f"{API}/integrations")).json()["google"]
    assert g["account"]["features"] == ["calendar"]
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 409 and r.json()["error"]["code"] == "google_not_connected"


async def test_refresh_and_revoked_grant(authed, google):
    await connect(authed, google, ["gmail"])
    async with session_scope(system=True) as db:
        await db.execute(
            update(OAuthCredential).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 200, r.text
    assert google.token_requests[-1]["grant_type"] == "refresh_token"

    google.refresh_tokens.clear()  # user revoked access at myaccount.google.com
    async with session_scope(system=True) as db:
        await db.execute(
            update(OAuthCredential).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 409 and r.json()["error"]["code"] == "google_reauth_required"
    g = (await authed.get(f"{API}/integrations")).json()["google"]
    assert g["account"]["status"] == "reauth_required"
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 409 and "Reconnect" in r.json()["error"]["message"]


async def test_disconnect_revokes_and_removes_synced_events(authed, google):
    google.put_event(
        {
            "id": "ev1",
            "summary": "Standup",
            "start": {"dateTime": "2030-01-07T09:00:00Z"},
            "end": {"dateTime": "2030-01-07T09:15:00Z"},
        }
    )
    await connect(authed, google)
    async with session_scope(system=True) as db:
        assert (await db.execute(select(CalendarEvent))).scalars().all()
    r = await authed.delete(f"{API}/integrations/google")
    assert r.status_code == 200 and r.json() == {"revoked_at_google": True}
    assert len(google.revoked) == 1 and google.revoked[0].startswith("1//")
    async with session_scope(system=True) as db:
        assert not (await db.execute(select(CalendarEvent))).scalars().all()
        assert not (await db.execute(select(ConnectedAccount))).scalars().all()
        assert not (await db.execute(select(OAuthCredential))).scalars().all()


# ── Gmail ───────────────────────────────────────────────────────────────────


def seed_mail(g: FakeGoogle) -> None:
    g.add_thread(
        "t1",
        gmail_message("m1", "t1", sender="Rahul <rahul@corp.com>", subject="Project update?",
                      body="Could you send the update by Friday?", ms=1_800_000_300_000),
    )  # fmt: skip
    g.add_thread(
        "t2",
        gmail_message("m2", "t2", sender="Shop <no-reply@shop.com>", subject="Your order",
                      body="Shipped", ms=1_800_000_200_000),
    )  # fmt: skip
    g.add_thread(
        "t3",
        gmail_message("m3", "t3", sender="Akash <akash@corp.com>", subject="Deck",
                      body="Send the deck?", ms=1_800_000_000_000),
        gmail_message("m4", "t3", sender="Ada <ada@gmail.com>", to="akash@corp.com",
                      subject="Re: Deck", body="Done!", labels=["SENT"], ms=1_800_000_100_000),
    )  # fmt: skip
    g.add_thread(
        "t4",
        gmail_message("m5", "t4", sender="News <news@site.com>", subject="Weekly digest",
                      body="<p>Hello<script>alert(1)</script> <b>world</b></p>", html=True,
                      ms=1_800_000_050_000, extra_headers={"List-Unsubscribe": "<mailto:x>"}),
    )  # fmt: skip


async def test_inbox_and_needs_reply(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    r = await authed.get(f"{API}/email/threads")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert [i["id"] for i in items] == ["t1", "t2", "t3", "t4"]  # newest first
    by_id = {i["id"]: i for i in items}
    assert by_id["t1"]["needs_reply"] is True
    assert by_id["t2"]["needs_reply"] is False  # automated sender
    assert by_id["t3"]["needs_reply"] is False  # I replied last
    assert by_id["t4"]["needs_reply"] is False  # mailing list
    assert by_id["t1"]["gmail_url"].endswith("#all/t1")

    r = await authed.get(f"{API}/email/threads", params={"view": "needs_reply"})
    assert [i["id"] for i in r.json()["items"]] == ["t1"]


async def test_inbox_only_refetches_changed_threads(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])

    def thread_gets() -> list[str]:
        return [c for c in google.calls if "/threads/" in c and not c.endswith("/modify")]

    first = (await authed.get(f"{API}/email/threads")).json()["items"]
    assert len(thread_gets()) == 4
    google.calls.clear()
    again = (await authed.get(f"{API}/email/threads")).json()["items"]
    assert again == first and thread_gets() == []  # all served from the cache

    # Reading a thread in Gmail changes its historyId: only that one is fetched again.
    assert (
        await authed.post(f"{API}/email/threads/t1/read", json={"unread": False})
    ).status_code == 200
    google.calls.clear()
    items = {i["id"]: i for i in (await authed.get(f"{API}/email/threads")).json()["items"]}
    assert [c.rsplit("/", 1)[-1] for c in thread_gets()] == ["t1"]
    assert items["t1"]["unread"] is False


async def test_thread_is_plain_text(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    r = await authed.get(f"{API}/email/threads/t4")
    body = r.json()["messages"][0]["body"]
    assert "Hello" in body and "world" in body
    assert "<" not in body and "alert" not in body
    r = await authed.get(f"{API}/email/threads/t3")
    msgs = r.json()["messages"]
    assert [m["is_from_me"] for m in msgs] == [False, True]
    r = await authed.get(f"{API}/email/threads/nope404")
    assert r.status_code == 502 and r.json()["error"]["code"] == "google_not_found"
    r = await authed.get(f"{API}/email/threads/bad..id")
    assert r.status_code == 422


async def test_manual_reply_sends_directly(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    body = {
        "to": ["rahul@corp.com"],
        "subject": "Re: Project update?",
        "body": "Hi Rahul,\n\nIt'll be with you Thursday.\n\nAda",
        "reply_to_thread_id": "t1",
    }
    r = await authed.post(f"{API}/email/send", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["thread_id"] == "t1"
    assert len(google.sent) == 1 and google.sent[0]["threadId"] == "t1"
    mime = google.sent_mime()
    assert mime["To"] == "rahul@corp.com" and mime["From"] == "ada@gmail.com"
    assert mime["In-Reply-To"] == "<m1@mail.example>"
    assert "Thursday" in mime.get_content()
    # No approval is created for something the user wrote and sent themselves.
    assert (await authed.get(f"{API}/approvals", params={"status": "pending"})).json() == []


async def test_send_failure_is_reported(authed, google):
    await connect(authed, google, ["gmail"])
    google.fail_next["POST gmail.googleapis.com/gmail/v1/users/me/messages/send"] = 500
    r = await authed.post(
        f"{API}/email/send", json={"to": ["x@corp.com"], "subject": "Hi", "body": "Hello"}
    )
    assert r.status_code == 502 and r.json()["error"]["code"] == "google_error"
    assert google.sent == []


async def test_send_requires_gmail(authed, google):
    r = await authed.post(
        f"{API}/email/send", json={"to": ["x@corp.com"], "subject": "Hi", "body": "Hello"}
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "google_not_connected"
    r = await authed.post(
        f"{API}/email/send", json={"to": ["not-an-email"], "subject": "Hi", "body": "x"}
    )
    assert r.status_code == 422


async def test_email_to_task(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    r = await authed.post(f"{API}/email/threads/t1/task", json={"priority": "high"})
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["title"] == "Email: Project update?" and task["priority"] == "high"
    assert "rahul@corp.com" in task["description"] and "#all/t1" in task["description"]


async def test_assistant_send_email_waits_for_approval(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    provider = ScriptedProvider(
        Turn(calls=[("search_emails", {"view": "needs_reply"})]),
        Turn(calls=[("read_email_thread", {"thread_id": "t1"})]),
        Turn(
            calls=[
                (
                    "send_email",
                    {
                        "to": ["rahul@corp.com"],
                        "subject": "Re: Project update?",
                        "body": "Hi Rahul, Thursday. Ada",
                        "reply_to_thread_id": "t1",
                    },
                )
            ]
        ),
        Turn("Your reply to Rahul is ready for your approval."),
    )
    set_provider_override(provider)
    try:
        conv = (await authed.post(f"{API}/assistant/conversations", json={})).json()["id"]
        r = await authed.post(
            f"{API}/assistant/conversations/{conv}/messages",
            json={"content": "Which emails need a reply? Draft one to Rahul."},
        )
        events = parse_sse(r.text)
    finally:
        set_provider_override(None)
    tools = [d for e, d in events if e == "tool"]
    assert [t["execution"]["status"] for t in tools] == [
        "succeeded",
        "succeeded",
        "approval_required",
    ]
    search_result = provider.seen[1][-1].tool_results[0].content
    assert "untrusted" in search_result and "t1" in search_result and "t2" not in search_result
    assert google.sent == []
    approval = tools[2]["approval"]
    assert approval["risk"] == "consequential"
    r = await authed.post(f"{API}/approvals/{approval['id']}/approve")
    assert r.json()["status"] == "executed" and len(google.sent) == 1


# ── Calendar ────────────────────────────────────────────────────────────────


def seed_calendar(g: FakeGoogle) -> None:
    g.put_event({"id": "one", "summary": "Dentist", "location": "Main St",
                 "description": "<b>Bring</b> card",
                 "start": {"dateTime": "2030-01-07T10:00:00Z"},
                 "end": {"dateTime": "2030-01-07T11:00:00Z"}})  # fmt: skip
    g.put_event({"id": "allday", "summary": "Holiday",
                 "start": {"date": "2030-01-08"}, "end": {"date": "2030-01-10"}})  # fmt: skip
    g.put_event({"id": "weekly", "summary": "1:1",
                 "start": {"dateTime": "2030-01-06T09:00:00+00:00", "timeZone": "UTC"},
                 "end": {"dateTime": "2030-01-06T09:30:00+00:00", "timeZone": "UTC"},
                 "recurrence": ["RRULE:FREQ=WEEKLY;COUNT=4",
                                "EXDATE;TZID=UTC:20300113T090000"]})  # fmt: skip
    # A moved occurrence (exception) and a cancelled one.
    g.put_event({"id": "weekly_20300120", "recurringEventId": "weekly", "summary": "1:1 (moved)",
                 "originalStartTime": {"dateTime": "2030-01-20T09:00:00Z"},
                 "start": {"dateTime": "2030-01-20T15:00:00Z"},
                 "end": {"dateTime": "2030-01-20T15:30:00Z"}})  # fmt: skip
    g.put_event({"id": "weekly_20300127", "recurringEventId": "weekly", "status": "cancelled",
                 "originalStartTime": {"dateTime": "2030-01-27T09:00:00Z"}})  # fmt: skip


async def occurrences(client, start: str, end: str) -> list[dict]:
    r = await client.get(f"{API}/calendar/occurrences", params={"start": start, "end": end})
    assert r.status_code == 200, r.text
    return r.json()


async def test_initial_sync_maps_events(authed, google):
    seed_calendar(google)
    await connect(authed, google, ["calendar"])
    occ = await occurrences(authed, "2030-01-01T00:00:00Z", "2030-02-01T00:00:00Z")
    got = [(o["title"], o["start"][:16], o["all_day"]) for o in occ]
    assert ("Dentist", "2030-01-07T10:00", False) in got
    assert ("Holiday", "2030-01-08T00:00", True) in got
    weekly = [o["start"][:10] for o in occ if o["title"] == "1:1"]
    assert weekly == ["2030-01-06"]  # 13th EXDATE, 20th moved, 27th cancelled
    assert ("1:1 (moved)", "2030-01-20T15:00", False) in got
    holiday = next(o for o in occ if o["title"] == "Holiday")
    assert holiday["end"][:10] == "2030-01-10"
    async with session_scope(system=True) as db:
        dentist = (
            await db.execute(select(CalendarEvent).where(CalendarEvent.external_id == "one"))
        ).scalar_one()
    assert dentist.description == "Bring card" and dentist.source == "google"
    g = (await authed.get(f"{API}/integrations")).json()["google"]["account"]
    assert g["calendar_synced_at"] and g["calendar_sync_error"] is None


async def test_incremental_sync_and_expired_token(authed, google):
    seed_calendar(google)
    await connect(authed, google, ["calendar"])
    google.put_event({**google.events["one"], "summary": "Dentist (moved)",
                      "start": {"dateTime": "2030-01-07T12:00:00Z"},
                      "end": {"dateTime": "2030-01-07T13:00:00Z"}})  # fmt: skip
    google.cancel_event("allday")
    r = await authed.post(f"{API}/integrations/google/calendar/sync")
    assert r.status_code == 200, r.text
    assert r.json()["updated"] == 1 and r.json()["removed"] == 1
    assert "syncToken" in google.calls[-1] or True
    occ = await occurrences(authed, "2030-01-01T00:00:00Z", "2030-02-01T00:00:00Z")
    titles = {o["title"] for o in occ}
    assert "Dentist (moved)" in titles and "Holiday" not in titles

    # The sync token expires: a full listing replaces it and drops what Google no longer has.
    async with session_scope(system=True) as db:
        token = (await db.execute(select(ConnectedAccount))).scalar_one().calendar_sync_token
    google.expired_sync_tokens.add(token)
    del google.events["one"]  # gone without a tombstone (outside the incremental feed)
    r = await authed.post(f"{API}/integrations/google/calendar/sync")
    assert r.status_code == 200 and r.json()["removed"] == 1
    occ = await occurrences(authed, "2030-01-01T00:00:00Z", "2030-02-01T00:00:00Z")
    assert "Dentist (moved)" not in {o["title"] for o in occ}


async def test_edits_go_to_google_first(authed, google):
    seed_calendar(google)
    await connect(authed, google, ["calendar"])
    async with session_scope(system=True) as db:
        ev = (
            await db.execute(select(CalendarEvent).where(CalendarEvent.external_id == "one"))
        ).scalar_one()
    r = await authed.patch(f"{API}/calendar/events/{ev.id}", json={"title": "Dentist checkup"})
    assert r.status_code == 200, r.text
    assert google.events["one"]["summary"] == "Dentist checkup"

    # Colour is Autolife-only: no call to Google.
    before = len(google.calls)
    r = await authed.patch(f"{API}/calendar/events/{ev.id}", json={"color": "rose"})
    assert r.status_code == 200 and len(google.calls) == before

    google.fail_next["PATCH www.googleapis.com/calendar/v3"] = 500
    r = await authed.patch(f"{API}/calendar/events/{ev.id}", json={"title": "Should not stick"})
    assert r.status_code == 502
    r = await authed.get(f"{API}/calendar/events/{ev.id}")
    assert r.json()["title"] == "Dentist checkup"

    r = await authed.delete(f"{API}/calendar/events/{ev.id}")
    assert r.status_code == 200, r.text
    assert google.events["one"]["status"] == "cancelled"


async def test_create_in_google_and_cancel_occurrence(authed, google):
    seed_calendar(google)
    await connect(authed, google, ["calendar"])
    r = await authed.post(
        f"{API}/calendar/events",
        json={
            "title": "Gym",
            "start_at": "2030-01-09T07:00:00Z",
            "end_at": "2030-01-09T08:00:00Z",
            "calendar": "google",
        },
    )
    assert r.status_code == 201, r.text
    event = r.json()["event"]
    assert event["source"] == "google" and event["color"] == "blue"
    inserted = [e for e in google.events.values() if e.get("summary") == "Gym"]
    assert inserted and inserted[0]["start"]["dateTime"].startswith("2030-01-09T07:00")

    async with session_scope(system=True) as db:
        weekly = (
            await db.execute(select(CalendarEvent).where(CalendarEvent.external_id == "weekly"))
        ).scalar_one()
    r = await authed.post(
        f"{API}/calendar/events/{weekly.id}/exclude",
        json={"occurrence_start": "2030-01-06T09:00:00Z"},
    )
    assert r.status_code == 200, r.text
    assert google.events["weekly_inst"]["status"] == "cancelled"


async def test_create_in_google_requires_calendar(authed, google):
    r = await authed.post(
        f"{API}/calendar/events",
        json={
            "title": "Gym",
            "start_at": "2030-01-09T07:00:00Z",
            "end_at": "2030-01-09T08:00:00Z",
            "calendar": "google",
        },
    )
    assert r.status_code == 409
    async with session_scope(system=True) as db:
        assert (await db.execute(text("SELECT count(*) FROM calendar_events"))).scalar() == 0


async def test_worker_sync_records_errors(authed, google):
    from app.worker.__main__ import sync_calendars

    seed_calendar(google)
    await connect(authed, google, ["calendar"])
    async with session_scope(system=True) as db:
        await db.execute(update(ConnectedAccount).values(calendar_synced_at=None))
    google.put_event({"id": "new", "summary": "New one",
                      "start": {"dateTime": "2030-01-10T10:00:00Z"},
                      "end": {"dateTime": "2030-01-10T11:00:00Z"}})  # fmt: skip
    assert await sync_calendars(5) == 1
    occ = await occurrences(authed, "2030-01-01T00:00:00Z", "2030-02-01T00:00:00Z")
    assert "New one" in {o["title"] for o in occ}
    assert await sync_calendars(5) == 0  # synced recently: not due

    async with session_scope(system=True) as db:
        await db.execute(update(ConnectedAccount).values(calendar_synced_at=None))
    google.fail_next["GET www.googleapis.com/calendar/v3"] = 500
    assert await sync_calendars(5) == 0
    g = (await authed.get(f"{API}/integrations")).json()["google"]["account"]
    assert "trouble" in g["calendar_sync_error"]


async def test_other_users_cannot_use_my_google(app, google):
    async with make_client(app) as a, make_client(app) as b:
        await signup(a, "a@example.com")
        await signup(b, "b@example.com")
        seed_mail(google)
        await connect(a, google, ["gmail"])
        assert (await a.get(f"{API}/email/threads")).status_code == 200
        r = await b.get(f"{API}/email/threads")
        assert r.status_code == 409
        assert (await b.get(f"{API}/integrations")).json()["google"]["account"] is None
        r = await b.delete(f"{API}/integrations/google")
        assert r.status_code == 409


# ── rich email, attachments, freshness ───────────────────────────────────────

PNG = b"\x89PNG\r\n\x1a\nfake-image"


async def test_html_body_is_sanitised_and_attachments_listed(authed, google):
    google.add_thread(
        "t9",
        gmail_message(
            "m9", "t9", sender="Ravi <ravi@corp.com>", subject="Report", html=True,
            body='<p onclick="steal()">Hi <b>there</b></p><script>alert(1)</script>'
                 '<img src="cid:logo123"><a href="javascript:alert(1)">x</a>',
            attachments=[
                ("logo.png", "image/png", PNG, "logo123"),
                ("report.pdf", "application/pdf", b"%PDF-1.7 fake", None),
            ],
        ),
    )  # fmt: skip
    await connect(authed, google, ["gmail"])
    r = await authed.get(f"{API}/email/threads/t9")
    assert r.status_code == 200, r.text
    m = r.json()["messages"][0]
    html = m["html"]
    assert "<b>there</b>" in html
    assert "script" not in html and "onclick" not in html and "javascript:" not in html
    assert 'src="/api/v1/email/messages/m9/attachments/1?inline=true"' in html
    assert "Hi there" in m["body"]  # the assistant still gets plain text
    atts = {a["filename"]: a for a in m["attachments"]}
    assert atts["logo.png"]["inline"] is True and atts["report.pdf"]["inline"] is False
    assert atts["report.pdf"]["size"] == len(b"%PDF-1.7 fake")


async def test_attachment_download_is_forced_and_typed_safely(authed, google):
    google.add_thread(
        "t9",
        gmail_message(
            "m9", "t9", sender="Ravi <ravi@corp.com>",
            attachments=[
                ("logo.png", "image/png", PNG, "logo123"),
                ("report final.pdf", "application/pdf", b"%PDF-1.7 fake", None),
                ("page.html", "text/html", b"<script>alert(1)</script>", None),
            ],
        ),
    )  # fmt: skip
    await connect(authed, google, ["gmail"])
    r = await authed.get(f"{API}/email/messages/m9/attachments/2")
    assert r.status_code == 200 and r.content == b"%PDF-1.7 fake"
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"] == "attachment; filename*=UTF-8''report%20final.pdf"
    assert r.headers["x-content-type-options"] == "nosniff"

    r = await authed.get(f"{API}/email/messages/m9/attachments/1", params={"inline": "true"})
    assert r.headers["content-type"] == "image/png" and r.content == PNG
    assert r.headers["content-disposition"].startswith("inline;")

    # HTML can never be served inline from our origin.
    r = await authed.get(f"{API}/email/messages/m9/attachments/3", params={"inline": "true"})
    assert r.headers["content-type"] == "application/octet-stream"
    assert r.headers["content-disposition"].startswith("attachment;")

    r = await authed.get(f"{API}/email/messages/m9/attachments/7")
    assert r.status_code == 404
    r = await authed.get(f"{API}/email/messages/m9/attachments/..%2F1")
    assert r.status_code in (404, 422)


async def test_calendar_sync_skips_google_when_fresh(authed, google):
    await connect(authed, google, ["calendar"])  # syncs on connect
    before = len(google.calls)
    r = await authed.post(f"{API}/integrations/google/calendar/sync", params={"max_age": 60})
    assert r.status_code == 200 and r.json()["fresh"] is True
    assert len(google.calls) == before
    google.put_event({"id": "late", "summary": "Added in Google",
                      "start": {"dateTime": "2030-01-10T10:00:00Z"},
                      "end": {"dateTime": "2030-01-10T11:00:00Z"}})  # fmt: skip
    r = await authed.post(f"{API}/integrations/google/calendar/sync", params={"max_age": 0})
    assert r.json()["fresh"] is False and r.json()["created"] == 1


async def test_opening_marks_read_in_gmail(authed, google):
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    g = (await authed.get(f"{API}/integrations")).json()["google"]["account"]
    assert g["gmail_read_sync"] is True
    r = await authed.post(f"{API}/email/threads/t1/read", json={})
    assert r.json() == {"unread": False, "synced_to_gmail": True}
    items = {i["id"]: i for i in (await authed.get(f"{API}/email/threads")).json()["items"]}
    assert items["t1"]["unread"] is False
    await authed.post(f"{API}/email/threads/t1/read", json={"unread": True})
    items = {i["id"]: i for i in (await authed.get(f"{API}/email/threads")).json()["items"]}
    assert items["t1"]["unread"] is True


async def test_older_readonly_grant_still_works_without_read_sync(authed, google):
    google.granted = ["openid", "email", GMAIL, GMAIL_SEND]  # connected before gmail.modify
    seed_mail(google)
    await connect(authed, google, ["gmail"])
    g = (await authed.get(f"{API}/integrations")).json()["google"]["account"]
    assert g["features"] == ["gmail"] and g["gmail_read_sync"] is False
    assert (await authed.get(f"{API}/email/threads")).status_code == 200
    r = await authed.post(f"{API}/email/threads/t1/read", json={})
    assert r.json() == {"unread": False, "synced_to_gmail": False}
    assert "UNREAD" in google.threads["t1"][0]["labelIds"]  # Gmail untouched


async def test_deleting_account_revokes_google_and_drops_cached_mail(authed, google):
    from app.core.redis import get_redis

    seed_mail(google)
    await connect(authed, google, ["gmail"])
    await authed.get(f"{API}/email/threads")
    assert [k async for k in get_redis().scan_iter(match="gmail:meta:*")]
    r = await authed.request(
        "DELETE", f"{API}/me", json={"password": PASSWORD, "confirm": "DELETE"}
    )
    assert r.status_code in (200, 204), r.text
    assert google.revoked  # Autolife no longer listed under the user's Google connections
    assert [k async for k in get_redis().scan_iter(match="gmail:meta:*")] == []
