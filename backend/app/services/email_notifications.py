"""Email: address verification and email copies of notifications.

Delivery is a queue in the notifications table. Every new notification starts with
email_status 'pending'; each worker tick:

1. skips (never sends) pending rows whose owner hasn't turned email on, hasn't verified the
   address, or that are older than MAX_AGE, and all of them when SMTP isn't configured;
2. claims the rest with FOR UPDATE SKIP LOCKED (safe with several workers) and sends each one,
   retrying failures with back-off up to MAX_ATTEMPTS before marking them 'failed'.

So turning email on never sends a backlog, and an unverified address never receives mail
other than the verification link its owner asked for.
"""

import html
import logging
import time
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.mailer import Mailer, MailError, build_message, send_async
from app.core.security import (
    email_token_valid,
    make_email_token,
    parse_email_token,
)
from app.core.timeutil import utcnow
from app.models.reminders import Notification
from app.models.user import User, UserPreferences
from app.repositories.activity import ActivityRepository

logger = logging.getLogger(__name__)

MAX_AGE = timedelta(hours=6)
MAX_ATTEMPTS = 5
BATCH = 50


class EmailUnavailable(AppError):
    code = "email_unavailable"


def _url(settings: Settings, path: str) -> str:
    return f"{settings.app_base_url.rstrip('/')}{path}"


def _layout(heading: str, body_html: str, button: tuple[str, str] | None, footer: str) -> str:
    btn = (
        f'<p style="margin:24px 0"><a href="{html.escape(button[1])}" style="background:#111;'
        "color:#fff;padding:10px 16px;border-radius:8px;text-decoration:none;"
        'display:inline-block">'
        f"{html.escape(button[0])}</a></p>"
        if button
        else ""
    )
    return (
        '<div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:520px;'
        'margin:0 auto;padding:24px;color:#111;line-height:1.5">'
        f'<p style="font-size:13px;color:#666;margin:0 0 16px">Autolife</p>'
        f'<h1 style="font-size:18px;margin:0 0 12px">{html.escape(heading)}</h1>'
        f"{body_html}{btn}"
        f'<p style="font-size:12px;color:#666;margin-top:32px">{footer}</p></div>'
    )


# ── verification ───────────────────────────────────────────────────


async def send_verification(
    db: AsyncSession, user: User, settings: Settings, mailer: Mailer
) -> None:
    if user.email_verified_at is not None:
        raise AppError("Your email address is already verified", code="already_verified")
    if not settings.smtp_configured:
        raise EmailUnavailable("Email delivery isn't set up on this server")
    token = make_email_token(str(user.id), user.email, settings.secret_key, time.time())
    link = _url(settings, f"/verify-email?token={token}")
    text = (
        "Confirm that this is your email address to receive Autolife notifications here:\n\n"
        f"{link}\n\nThe link works for 24 hours. If you didn't ask for this, ignore this email."
    )
    body = "<p>Confirm that this is your email address to receive Autolife notifications here.</p>"
    footer = "The link works for 24 hours. If you didn't ask for this, ignore this email."
    msg = build_message(
        settings,
        to=user.email,
        subject="Confirm your email address",
        text=text,
        html=_layout("Confirm your email address", body, ("Confirm email address", link), footer),
    )
    try:
        await send_async(mailer, msg)
    except MailError as exc:
        logger.warning("verification email to user %s failed: %s", user.id, exc)
        raise AppError(
            "Couldn't send the email right now. Please try again in a few minutes.",
            code="email_send_failed",
        ) from exc
    await ActivityRepository(db).add(user_id=user.id, action="account.verification_sent")
    logger.info("verification email sent to user %s", user.id)


async def verify_token(db: AsyncSession, token: str, settings: Settings) -> User:
    invalid = AppError("This link is invalid or has expired", code="invalid_token")
    parsed = parse_email_token(token)
    if parsed is None:
        raise invalid
    user_id, expires, signature = parsed
    try:
        uid = uuid.UUID(user_id)
    except ValueError:
        raise invalid from None
    user = await db.get(User, uid)
    if user is None or not email_token_valid(
        user_id, user.email, expires, signature, settings.secret_key, time.time()
    ):
        raise invalid
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
        await ActivityRepository(db).add(user_id=user.id, action="account.email_verified")
        logger.info("email verified for user %s", user.id)
    return user


# ── notification delivery ──────────────────────────────────────────


def _notification_message(settings: Settings, n: Notification, to: str):
    link = _url(settings, n.link or "/home")
    prefs = _url(settings, "/settings?tab=preferences")
    text = n.title + (f"\n\n{n.body}" if n.body else "") + f"\n\nOpen in Autolife: {link}\n"
    text += f"\nYou get these because email notifications are on. Turn them off: {prefs}\n"
    body = f'<p style="white-space:pre-wrap">{html.escape(n.body)}</p>' if n.body else ""
    footer = (
        "You get these because email notifications are on. "
        f'<a href="{html.escape(prefs)}" style="color:#666">Turn them off</a>.'
    )
    return build_message(
        settings,
        to=to,
        subject=n.title,
        text=text,
        html=_layout(n.title, body, ("Open in Autolife", link), footer),
    )


def _due(n: Notification, now: datetime) -> bool:
    if n.email_last_attempt_at is None:
        return True
    return n.email_last_attempt_at + timedelta(minutes=2**n.email_attempts) <= now


async def deliver_pending(
    db: AsyncSession, settings: Settings, mailer: Mailer, now: datetime | None = None
) -> int:
    """One round of the email queue. The caller commits. Returns the number sent."""
    now = now or utcnow()
    pending = Notification.email_status == "pending"
    if not settings.smtp_configured:
        await db.execute(update(Notification).where(pending).values(email_status="skipped"))
        return 0

    wants_email = exists().where(
        UserPreferences.user_id == Notification.user_id,
        UserPreferences.notify_email.is_(True),
        User.id == Notification.user_id,
        User.email_verified_at.is_not(None),
    )
    await db.execute(
        update(Notification)
        .where(pending, or_(Notification.created_at < now - MAX_AGE, ~wants_email))
        .values(email_status="skipped")
        .execution_options(synchronize_session=False)
    )

    rows = (
        await db.execute(
            select(Notification, User.email)
            .join(User, User.id == Notification.user_id)
            .where(and_(pending))
            .order_by(Notification.created_at)
            .limit(BATCH)
            .with_for_update(of=Notification, skip_locked=True)
            .execution_options(populate_existing=True)
        )
    ).all()
    sent = 0
    for n, email in rows:
        if not _due(n, now):
            continue
        n.email_last_attempt_at = now
        try:
            await send_async(mailer, _notification_message(settings, n, email))
        except MailError as exc:
            n.email_attempts += 1
            n.email_error = str(exc)[:300]
            if n.email_attempts >= MAX_ATTEMPTS:
                n.email_status = "failed"
                logger.error("giving up emailing notification %s: %s", n.id, exc)
            else:
                logger.warning(
                    "emailing notification %s failed (attempt %d): %s",
                    n.id,
                    n.email_attempts,
                    exc,
                )
            continue
        n.email_status = "sent"
        n.email_error = None
        sent += 1
    if sent:
        logger.info("emailed %d notification(s)", sent)
    return sent
