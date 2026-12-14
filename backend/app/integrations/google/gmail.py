"""Gmail REST API client: thread lists, thread bodies, attachments and sending.

Email content is untrusted. The assistant only ever sees the plain-text body. The HTML body is
passed to the browser only after stripping active content, and the browser renders it inside a
sandboxed frame with no scripts (see email-frame.tsx).
Docs: https://developers.google.com/gmail/api/reference/rest
"""

import asyncio
import base64
import html
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser
from typing import Any, Protocol

import httpx

from app.core.errors import NotFoundError
from app.integrations.google.http import request

API = "https://gmail.googleapis.com/gmail/v1/users/me"
META_HEADERS = [
    "From", "To", "Cc", "Subject", "Date", "Message-ID", "References",
    "List-Unsubscribe", "Precedence", "Auto-Submitted",
]  # fmt: skip
MAX_BODY_CHARS = 20_000
MAX_HTML_CHARS = 600_000  # bigger HTML bodies fall back to plain text
CONCURRENCY = 10  # Gmail allows ~25 threads.get per user per second
AUTOMATED_SENDER = re.compile(
    r"(no-?reply|do-?not-?reply|notifications?|mailer-daemon|postmaster|newsletter|bounce)",
    re.IGNORECASE,
)
BULK_CATEGORIES = {"CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL", "CATEGORY_UPDATES", "CATEGORY_FORUMS"}


@dataclass
class Address:
    name: str
    email: str


@dataclass
class Attachment:
    part_id: str  # stable within a message (Gmail's attachmentId is not)
    filename: str
    mime_type: str
    size: int
    content_id: str | None  # set for inline images referenced as cid: in the HTML
    attachment_id: str = ""


@dataclass
class GmailMessage:
    id: str
    thread_id: str
    sender: Address
    to: list[Address]
    cc: list[Address]
    subject: str
    date: datetime
    snippet: str
    labels: list[str]
    headers: dict[str, str]
    body: str = ""
    html: str | None = None
    attachments: list[Attachment] = field(default_factory=list)

    @property
    def automated(self) -> bool:
        h = self.headers
        return bool(
            AUTOMATED_SENDER.search(self.sender.email.split("@")[0])
            or "list-unsubscribe" in h
            or h.get("precedence", "").lower() in ("bulk", "list", "junk")
            or h.get("auto-submitted", "no").lower() != "no"
        )


@dataclass
class GmailThread:
    id: str
    history_id: str
    messages: list[GmailMessage] = field(default_factory=list)

    @property
    def last(self) -> GmailMessage:
        return self.messages[-1]

    @property
    def subject(self) -> str:
        return next((m.subject for m in self.messages if m.subject), "(no subject)")

    @property
    def labels(self) -> set[str]:
        return {label for m in self.messages for label in m.labels}

    @property
    def unread(self) -> bool:
        return "UNREAD" in self.labels

    def needs_reply(self, me: str) -> bool:
        """Heuristic: the latest message came from a real person, not me, and sits in the inbox."""
        if not self.messages:
            return False
        last = self.last
        return (
            last.sender.email.lower() != me.lower()
            and "SENT" not in last.labels
            and "INBOX" in last.labels
            and not (BULK_CATEGORIES & set(last.labels))
            and not last.automated
        )


# ── parsing ───────────────────────────────────────────────────────────────────


def _addr(value: str) -> Address:
    name, email = parseaddr(value)
    return Address(name=name or email, email=email)


def _addrs(value: str) -> list[Address]:
    return [Address(name=n or e, email=e) for n, e in getaddresses([value]) if e]


class _TextExtractor(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "blockquote", "table"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style", "head"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "head") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    parser = _TextExtractor()
    try:
        parser.feed(markup)
        parser.close()
    except Exception:  # malformed HTML: fall back to crude tag stripping
        return html.unescape(re.sub(r"<[^>]+>", " ", markup))
    return "".join(parser.parts)


def _decode(data: str) -> str:
    raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    return raw.decode("utf-8", errors="replace")


def _find_part(part: dict[str, Any], mime: str) -> str | None:
    if part.get("mimeType") == mime and part.get("body", {}).get("data"):
        if part.get("filename"):  # an attachment, not the body
            return None
        return _decode(part["body"]["data"])
    for child in part.get("parts", []) or []:
        found = _find_part(child, mime)
        if found is not None:
            return found
    return None


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n")
    text = re.sub(r"[ \t ]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > MAX_BODY_CHARS:
        text = text[:MAX_BODY_CHARS].rstrip() + "\n\n[… message truncated]"
    return text


def body_text(payload: dict[str, Any]) -> str:
    plain = _find_part(payload, "text/plain")
    if plain is not None:
        return _clean(plain)
    markup = _find_part(payload, "text/html")
    return _clean(html_to_text(markup)) if markup is not None else ""


_ACTIVE_BLOCKS = re.compile(
    r"<(script|iframe|object|embed|frameset|applet|noscript)\b.*?(</\1\s*>|$)",
    re.IGNORECASE | re.DOTALL,
)
_ACTIVE_TAGS = re.compile(r"<(script|iframe|object|embed|base|link|meta|frame|form)\b[^>]*>", re.I)
_EVENT_ATTRS = re.compile(r"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", re.IGNORECASE)
_JS_URLS = re.compile(
    r"(href|src|action)\s*=\s*([\"']?)\s*(javascript|vbscript|data:text/html)", re.I
)


def sanitize_html(markup: str) -> str:
    """Defence in depth only: the frame that renders this has scripts disabled by its sandbox
    and its Content-Security-Policy. This strips the obvious active content as well."""
    markup = _ACTIVE_BLOCKS.sub("", markup)
    markup = _ACTIVE_TAGS.sub("", markup)
    markup = _EVENT_ATTRS.sub("", markup)
    return _JS_URLS.sub(r"\1=\2#blocked-", markup)


def _attachments(part: dict[str, Any], out: list[Attachment]) -> list[Attachment]:
    body = part.get("body", {}) or {}
    if body.get("attachmentId") and part.get("partId"):
        headers = {h["name"].lower(): h["value"] for h in part.get("headers", []) or []}
        cid = headers.get("content-id", "").strip().strip("<>") or None
        out.append(
            Attachment(
                part_id=part["partId"],
                filename=part.get("filename") or ("image" if cid else "attachment"),
                mime_type=(part.get("mimeType") or "application/octet-stream").lower(),
                size=int(body.get("size", 0)),
                content_id=cid,
                attachment_id=body["attachmentId"],
            )
        )
    for child in part.get("parts", []) or []:
        _attachments(child, out)
    return out


def find_part(part: dict[str, Any], part_id: str) -> dict[str, Any] | None:
    if part.get("partId") == part_id:
        return part
    for child in part.get("parts", []) or []:
        found = find_part(child, part_id)
        if found is not None:
            return found
    return None


def parse_message(raw: dict[str, Any], *, with_body: bool) -> GmailMessage:
    payload = raw.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    return GmailMessage(
        id=raw["id"],
        thread_id=raw["threadId"],
        sender=_addr(headers.get("from", "")),
        to=_addrs(headers.get("to", "")),
        cc=_addrs(headers.get("cc", "")),
        subject=headers.get("subject", "").strip(),
        date=datetime.fromtimestamp(int(raw.get("internalDate", "0")) / 1000, tz=UTC),
        snippet=html.unescape(raw.get("snippet", "")),
        labels=raw.get("labelIds", []),
        headers=headers,
        body=body_text(payload) if with_body else "",
        html=_html_body(payload) if with_body else None,
        attachments=_attachments(payload, []) if with_body else [],
    )


def _html_body(payload: dict[str, Any]) -> str | None:
    markup = _find_part(payload, "text/html")
    if markup is None or len(markup) > MAX_HTML_CHARS:
        return None
    return sanitize_html(markup)


def parse_thread(raw: dict[str, Any], *, with_body: bool) -> GmailThread:
    msgs = [parse_message(m, with_body=with_body) for m in raw.get("messages", [])]
    msgs.sort(key=lambda m: m.date)
    return GmailThread(id=raw["id"], history_id=str(raw.get("historyId", "")), messages=msgs)


# ── API ───────────────────────────────────────────────────────────────────────


class MetadataCache(Protocol):
    async def get_many(self, ids: list[tuple[str, str]]) -> dict[str, dict[str, Any]]: ...
    async def put_many(self, raw: dict[str, dict[str, Any]]) -> None: ...


class GmailClient:
    def __init__(self, client: httpx.AsyncClient, token: str):
        self.client = client
        self.token = token

    async def list_thread_ids(
        self, *, query: str, label: str | None, limit: int, page_token: str | None
    ) -> tuple[list[tuple[str, str]], str | None]:
        """Thread ids with their historyId (changes whenever the thread changes) + next page."""
        params: dict[str, Any] = {"maxResults": limit, "q": query}
        if label:
            params["labelIds"] = label
        if page_token:
            params["pageToken"] = page_token
        resp = await request(
            self.client, "GET", f"{API}/threads", self.token, "list emails", params=params
        )
        body = resp.json()
        threads = [(t["id"], str(t.get("historyId", ""))) for t in body.get("threads", [])]
        return threads, body.get("nextPageToken")

    async def get_thread_raw(self, thread_id: str, *, full: bool) -> dict[str, Any]:
        params: list[tuple[str, str]] = [("format", "full" if full else "metadata")]
        if not full:
            params += [("metadataHeaders", h) for h in META_HEADERS]
        resp = await request(
            self.client,
            "GET",
            f"{API}/threads/{thread_id}",
            self.token,
            "open the email",
            params=params,
        )
        data: dict[str, Any] = resp.json()
        return data

    async def get_thread(self, thread_id: str, *, full: bool) -> GmailThread:
        return parse_thread(await self.get_thread_raw(thread_id, full=full), with_body=full)

    async def get_threads(
        self, ids: list[tuple[str, str]], cache: "MetadataCache | None" = None
    ) -> list[GmailThread]:
        """Thread metadata for a list page. With a cache, only threads whose historyId changed
        since they were last seen are fetched from Gmail."""
        cached = await cache.get_many(ids) if cache else {}
        sem = asyncio.Semaphore(CONCURRENCY)
        fresh: dict[str, dict[str, Any]] = {}

        async def one(tid: str) -> None:
            async with sem:
                fresh[tid] = await self.get_thread_raw(tid, full=False)

        await asyncio.gather(*(one(tid) for tid, _h in ids if tid not in cached))
        if cache and fresh:
            await cache.put_many(fresh)
        return [parse_thread(cached.get(tid) or fresh[tid], with_body=False) for tid, _h in ids]

    async def get_attachment(self, message_id: str, part_id: str) -> tuple[Attachment, bytes]:
        """Looks the part up again (attachment ids change between fetches), then downloads it."""
        resp = await request(
            self.client,
            "GET",
            f"{API}/messages/{message_id}",
            self.token,
            "open the email",
            params={"format": "full"},
        )
        payload = resp.json().get("payload", {})
        part = find_part(payload, part_id)
        found = _attachments(part, []) if part else []
        if not found or found[0].part_id != part_id:
            raise NotFoundError("That attachment no longer exists.")
        att = found[0]
        resp = await request(
            self.client,
            "GET",
            f"{API}/messages/{message_id}/attachments/{att.attachment_id}",
            self.token,
            "download the attachment",
        )
        data = resp.json().get("data", "")
        return att, base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))

    async def set_unread(self, thread_id: str, unread: bool) -> None:
        change = "addLabelIds" if unread else "removeLabelIds"
        await request(
            self.client,
            "POST",
            f"{API}/threads/{thread_id}/modify",
            self.token,
            "update the email",
            json={change: ["UNREAD"]},
        )

    async def send(self, message: EmailMessage, thread_id: str | None) -> dict[str, Any]:
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
        body: dict[str, Any] = {"raw": raw}
        if thread_id:
            body["threadId"] = thread_id
        resp = await request(
            self.client, "POST", f"{API}/messages/send", self.token, "send the email", json=body
        )
        return resp.json()


def build_message(
    *,
    sender: str,
    to: list[str],
    cc: list[str],
    subject: str,
    body: str,
    in_reply_to: str | None = None,
    references: str | None = None,
) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = f"{references} {in_reply_to}".strip() if references else in_reply_to
    msg.set_content(body)
    return msg
