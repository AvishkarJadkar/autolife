from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Path, Query, Response

from app.ai.types import ProviderError
from app.api.deps import DB, Ctx
from app.api.v1.assistant import _provider_error
from app.core.rate_limit import enforce_rate_limit
from app.schemas.email import (
    EmailTaskIn,
    EmailView,
    ReadStateIn,
    ReadStateOut,
    SendEmailIn,
    SentEmailOut,
    ThreadDetailOut,
    ThreadListOut,
    ThreadSummaryTextOut,
)
from app.schemas.tasks import TaskOut
from app.services.email import EmailService
from app.services.tasks import TaskService

router = APIRouter(prefix="/email", tags=["email"])
ThreadId = Annotated[str, Path(max_length=64, pattern=r"^[A-Za-z0-9]+$")]
MessageId = Annotated[str, Path(max_length=64, pattern=r"^[A-Za-z0-9]+$")]
PartId = Annotated[str, Path(max_length=32, pattern=r"^[0-9.]+$")]
# Only these may display inline (in the reader); everything else is download-only.
INLINE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


@router.get("/threads", response_model=ThreadListOut)
async def threads(
    db: DB,
    ctx: Ctx,
    view: EmailView = "inbox",
    q: Annotated[str | None, Query(max_length=300)] = None,
    page_token: Annotated[str | None, Query(max_length=200)] = None,
) -> ThreadListOut:
    return await EmailService(db, ctx).list_threads(view=view, q=q, page_token=page_token)


@router.get("/threads/{thread_id}", response_model=ThreadDetailOut)
async def thread(thread_id: ThreadId, db: DB, ctx: Ctx) -> ThreadDetailOut:
    return await EmailService(db, ctx).thread(thread_id)


@router.post("/threads/{thread_id}/read", response_model=ReadStateOut)
async def read_state(thread_id: ThreadId, body: ReadStateIn, db: DB, ctx: Ctx) -> ReadStateOut:
    """Mark a thread read (the app does this when you open it) or unread, in Gmail."""
    await enforce_rate_limit(f"email_read:{ctx.user_id}", 300, 600)
    return await EmailService(db, ctx).set_unread(thread_id, body.unread)


@router.post("/threads/{thread_id}/summary", response_model=ThreadSummaryTextOut)
async def summary(
    thread_id: ThreadId, db: DB, ctx: Ctx, refresh: bool = False
) -> ThreadSummaryTextOut:
    await enforce_rate_limit(f"email_summary:{ctx.user_id}", 30, 3600)
    try:
        return await EmailService(db, ctx).summarize(thread_id, refresh=refresh)
    except ProviderError as exc:
        raise _provider_error(exc) from exc


@router.post("/threads/{thread_id}/task", response_model=TaskOut, status_code=201)
async def to_task(thread_id: ThreadId, body: EmailTaskIn, db: DB, ctx: Ctx) -> TaskOut:
    task = await EmailService(db, ctx).to_task(thread_id, body)
    return TaskService(db, ctx).to_out(task)


@router.post("/send", response_model=SentEmailOut, status_code=201)
async def send(body: SendEmailIn, db: DB, ctx: Ctx) -> SentEmailOut:
    """Sends an email the user wrote and sent from the Email page.

    The user is the author here, so it goes straight out (CSRF-protected, rate limited and
    recorded in the activity log). Emails the *assistant* drafts never use this route: its
    send_email tool always goes through an approval showing the full message first."""
    await enforce_rate_limit(f"email_send:{ctx.user_id}", 30, 3600)
    sent = await EmailService(db, ctx).send(body)
    return SentEmailOut(id=sent["id"], thread_id=sent["thread_id"])


@router.get("/messages/{message_id}/attachments/{part_id}", response_class=Response)
async def attachment(
    message_id: MessageId, part_id: PartId, db: DB, ctx: Ctx, inline: bool = False
) -> Response:
    """Streams an attachment from Gmail. Untrusted content: downloads are forced with
    Content-Disposition: attachment; only plain image types may be shown inline."""
    await enforce_rate_limit(f"email_attachment:{ctx.user_id}", 300, 600)
    att, data = await EmailService(db, ctx).attachment(message_id, part_id)
    show_inline = inline and att.mime_type in INLINE_TYPES
    disposition = "inline" if show_inline else "attachment"
    return Response(
        content=data,
        media_type=att.mime_type if show_inline else "application/octet-stream",
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(att.filename)}",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "private, max-age=3600",
        },
    )
