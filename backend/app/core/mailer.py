"""Outgoing email over SMTP.

Mail is sent with the standard library's smtplib in a worker thread, so a slow mail server
never blocks the event loop. Tests replace the mailer through the `get_mailer` dependency
(API) or by passing one to the delivery functions (worker).
"""

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)


class MailError(Exception):
    """The mail server refused or couldn't be reached. The message is safe to store."""


class Mailer(Protocol):
    def send(self, message: EmailMessage) -> None: ...


def _one_line(value: str) -> str:
    # Header values never carry line breaks (header injection).
    return " ".join(value.split())


def build_message(
    settings: Settings, *, to: str, subject: str, text: str, html: str | None = None
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = settings.smtp_from or ""
    msg["To"] = _one_line(to)
    msg["Subject"] = _one_line(subject)[:200]
    domain = (settings.smtp_from or "autolife.local").rsplit("@", 1)[-1].strip("> ")
    msg["Message-ID"] = make_msgid(domain=domain or None)
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


class SMTPMailer:
    def __init__(self, settings: Settings):
        self.settings = settings

    def send(self, message: EmailMessage) -> None:
        s = self.settings
        if not s.smtp_configured:
            raise MailError("Email delivery isn't set up on this server")
        try:
            if s.smtp_security == "ssl":
                server: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_host or "",
                    s.smtp_port,
                    timeout=s.smtp_timeout_seconds,
                    context=ssl.create_default_context(),
                )
            else:
                server = smtplib.SMTP(
                    s.smtp_host or "", s.smtp_port, timeout=s.smtp_timeout_seconds
                )
            with server:
                if s.smtp_security == "starttls":
                    server.starttls(context=ssl.create_default_context())
                if s.smtp_username:
                    password = s.smtp_password.get_secret_value() if s.smtp_password else ""
                    server.login(s.smtp_username, password)
                server.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            # Never include credentials; smtplib errors carry the server's reply only.
            raise MailError(f"{type(exc).__name__}: {exc}"[:300]) from exc


async def send_async(mailer: Mailer, message: EmailMessage) -> None:
    await asyncio.to_thread(mailer.send, message)


def get_mailer_for(settings: Settings) -> Mailer:
    return SMTPMailer(settings)
