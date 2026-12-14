"""Email: address verification and email copies of notifications (SMTP replaced by a fake)."""

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import pytest
from sqlalchemy import select

from app.api.deps import get_mailer
from app.core.mailer import MailError
from app.db.session import session_scope
from app.models.reminders import Notification
from app.services.email_notifications import MAX_ATTEMPTS, deliver_pending
from app.services.reminders import dispatch_due_reminders
from tests.conftest import make_client, signup


class FakeMailer:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []
        self.fail_with: str | None = None

    def send(self, message: EmailMessage) -> None:
        if self.fail_with:
            raise MailError(self.fail_with)
        self.sent.append(message)

    def text(self, i: int = -1) -> str:
        return self.sent[i].get_body(("plain",)).get_content()


@pytest.fixture
def smtp(settings):
    return settings.model_copy(
        update={"smtp_host": "smtp.test", "smtp_from": "Autolife <no-reply@autolife.test>"}
    )


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def mail_app(app, smtp, mailer):
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: smtp
    app.dependency_overrides[get_mailer] = lambda: mailer
    return app


@pytest.fixture
async def user(mail_app):
    async with make_client(mail_app) as c:
        r = await signup(c, "mia@example.com")
        assert r.status_code == 201
        yield c


def token_from(mailer: FakeMailer) -> str:
    text = mailer.text()
    return text.split("/verify-email?token=", 1)[1].split()[0]


async def verify(client, mailer) -> None:
    assert (await client.post("/api/v1/me/email/verification")).status_code == 200
    r = await client.post("/api/v1/auth/verify-email", json={"token": token_from(mailer)})
    assert r.status_code == 200, r.text


async def deliver(settings, mailer, now=None) -> int:
    async with session_scope(system=True) as db:
        return await deliver_pending(db, settings, mailer, now=now)


async def fire_reminder(client, title="Pay rent", notes="Before noon") -> None:
    when = datetime.now(UTC) + timedelta(minutes=5)
    r = await client.post(
        "/api/v1/reminders", json={"title": title, "notes": notes, "remind_at": when.isoformat()}
    )
    assert r.status_code == 201, r.text
    async with session_scope(system=True) as db:
        await dispatch_due_reminders(db, now=when + timedelta(seconds=1))


async def statuses() -> list[str]:
    async with session_scope(system=True) as db:
        return list((await db.execute(select(Notification.email_status))).scalars())


# ── verification ───────────────────────────────────────────────────


async def test_user_reports_email_state(user):
    me = (await user.get("/api/v1/auth/me")).json()
    assert me["email_verified"] is False and me["email_delivery_available"] is True


async def test_verification_link_verifies_once(user, mailer):
    r = await user.post("/api/v1/me/email/verification")
    assert r.status_code == 200
    msg = mailer.sent[-1]
    assert msg["To"] == "mia@example.com" and "Confirm" in msg["Subject"]
    assert "http://localhost:3000/verify-email?token=" in mailer.text()

    # The link works without being signed in.
    async with make_client(user._transport.app) as anon:  # type: ignore[attr-defined]
        r = await anon.post("/api/v1/auth/verify-email", json={"token": token_from(mailer)})
    assert r.status_code == 200, r.text
    assert (await user.get("/api/v1/auth/me")).json()["email_verified"] is True
    log = (await user.get("/api/v1/activity", params={"category": "security"})).json()
    assert {"account.verification_sent", "account.email_verified"} <= {
        e["action"] for e in log["items"]
    }

    # Already verified: no second email.
    r = await user.post("/api/v1/me/email/verification")
    assert r.status_code == 400 and r.json()["error"]["code"] == "already_verified"


async def test_tampered_or_foreign_tokens_are_rejected(user, mailer, mail_app):
    await user.post("/api/v1/me/email/verification")
    token = token_from(mailer)
    uid, exp, sig = token.split(".")
    for bad in (
        f"{uid}.{int(exp) + 60}.{sig}",  # longer expiry
        f"{uid}.{exp}.{sig[:-2]}AA",  # forged signature
        "not-a-token-at-all",
    ):
        r = await user.post("/api/v1/auth/verify-email", json={"token": bad})
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_token"

    # Another user's id with Mia's signature doesn't verify them.
    async with make_client(mail_app) as other:
        await signup(other, "eve@example.com")
        eve_id = (await other.get("/api/v1/auth/me")).json()["id"]
        r = await other.post("/api/v1/auth/verify-email", json={"token": f"{eve_id}.{exp}.{sig}"})
        assert r.status_code == 400
        assert (await other.get("/api/v1/auth/me")).json()["email_verified"] is False


async def test_expired_token_is_rejected(user, mailer, monkeypatch):
    await user.post("/api/v1/me/email/verification")
    token = token_from(mailer)
    import app.services.email_notifications as svc

    real = svc.time.time
    monkeypatch.setattr(svc.time, "time", lambda: real() + 25 * 3600)
    r = await user.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 400


async def test_send_failure_is_reported_not_hidden(user, mailer):
    mailer.fail_with = "SMTPServerDisconnected: gone"
    r = await user.post("/api/v1/me/email/verification")
    assert r.status_code == 400 and r.json()["error"]["code"] == "email_send_failed"


async def test_without_smtp_email_is_unavailable(authed):
    me = (await authed.get("/api/v1/auth/me")).json()
    assert me["email_delivery_available"] is False
    r = await authed.post("/api/v1/me/email/verification")
    assert r.json()["error"]["code"] == "email_unavailable"
    r = await authed.patch("/api/v1/me/preferences", json={"notify_email": True})
    assert r.status_code == 400 and r.json()["error"]["code"] == "email_unavailable"


async def test_email_notifications_need_a_verified_address(user, mailer):
    r = await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    assert r.status_code == 400 and r.json()["error"]["code"] == "email_unverified"
    await verify(user, mailer)
    r = await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    assert r.status_code == 200 and r.json()["preferences"]["notify_email"] is True


# ── delivery ───────────────────────────────────────────────────────


async def test_notification_is_emailed_once(user, mailer, smtp):
    await verify(user, mailer)
    await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    mailer.sent.clear()

    await fire_reminder(user)
    assert await deliver(smtp, mailer) == 1
    msg = mailer.sent[0]
    assert msg["Subject"] == "Pay rent" and msg["To"] == "mia@example.com"
    assert "Before noon" in mailer.text() and "/reminders" in mailer.text()
    assert msg["Auto-Submitted"] == "auto-generated"
    assert await statuses() == ["sent"]

    assert await deliver(smtp, mailer) == 0  # never twice
    assert len(mailer.sent) == 1


async def test_not_emailed_when_off_unverified_or_no_smtp(user, mailer, smtp, settings):
    # Email off (default): skipped, and turning it on later doesn't send the backlog.
    await fire_reminder(user)
    assert await deliver(smtp, mailer) == 0
    assert await statuses() == ["skipped"]
    await verify(user, mailer)
    await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    mailer.sent.clear()
    assert await deliver(smtp, mailer) == 0 and mailer.sent == []

    # SMTP removed from the server: everything pending is skipped.
    await fire_reminder(user, title="Second")
    assert await deliver(settings, mailer) == 0
    assert sorted(await statuses()) == ["skipped", "skipped"]


async def test_failures_retry_with_backoff_then_give_up(user, mailer, smtp):
    await verify(user, mailer)
    await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    await fire_reminder(user)
    mailer.sent.clear()
    mailer.fail_with = "SMTPDataError: 451 try later"

    now = datetime.now(UTC)
    assert await deliver(smtp, mailer, now=now) == 0
    assert await deliver(smtp, mailer, now=now + timedelta(seconds=30)) == 0  # backing off
    async with session_scope(system=True) as db:
        n = (await db.execute(select(Notification))).scalar_one()
        assert (n.email_status, n.email_attempts) == ("pending", 1)
        assert "451" in (n.email_error or "")

    for i in range(1, MAX_ATTEMPTS):
        now += timedelta(minutes=2**i + 1)
        await deliver(smtp, mailer, now=now)
    assert await statuses() == ["failed"]

    mailer.fail_with = None
    assert await deliver(smtp, mailer, now=now + timedelta(hours=1)) == 0
    assert mailer.sent == []


async def test_old_notifications_are_not_emailed(user, mailer, smtp):
    await verify(user, mailer)
    await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    await fire_reminder(user)
    mailer.sent.clear()
    assert await deliver(smtp, mailer, now=datetime.now(UTC) + timedelta(hours=7)) == 0
    assert await statuses() == ["skipped"] and mailer.sent == []


async def test_header_injection_is_neutralised(user, mailer, smtp):
    await verify(user, mailer)
    await user.patch("/api/v1/me/preferences", json={"notify_email": True})
    await fire_reminder(user, title="Hi\r\nBcc: victim@example.com")
    mailer.sent.clear()
    await deliver(smtp, mailer)
    msg = mailer.sent[0]
    assert msg["Bcc"] is None and "\n" not in msg["Subject"]
