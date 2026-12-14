from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.tasks import Priority

EmailView = Literal["inbox", "needs_reply", "sent", "all"]


class EmailAddressOut(BaseModel):
    name: str
    email: str


class ThreadSummaryOut(BaseModel):
    id: str
    subject: str
    participants: list[EmailAddressOut]  # latest sender first
    snippet: str
    last_message_at: datetime
    message_count: int
    unread: bool
    needs_reply: bool
    gmail_url: str


class ThreadListOut(BaseModel):
    items: list[ThreadSummaryOut]
    next_page_token: str | None
    account_email: str


class AttachmentOut(BaseModel):
    part_id: str
    filename: str
    mime_type: str
    size: int
    inline: bool  # an image shown inside the HTML body


class EmailMessageOut(BaseModel):
    id: str
    sender: EmailAddressOut
    to: list[EmailAddressOut]
    cc: list[EmailAddressOut]
    date: datetime
    subject: str
    body: str  # plain text (what the assistant sees)
    # Sanitised HTML for the sandboxed reader, with cid: images pointing at the attachment URL.
    html: str | None
    attachments: list[AttachmentOut]
    is_from_me: bool


class ThreadDetailOut(BaseModel):
    id: str
    subject: str
    messages: list[EmailMessageOut]
    needs_reply: bool
    gmail_url: str
    account_email: str


class ThreadSummaryTextOut(BaseModel):
    text: str
    model: str | None
    cached: bool


Recipients = Annotated[list[EmailStr], Field(max_length=20)]


class SendEmailIn(BaseModel):
    to: Annotated[list[EmailStr], Field(min_length=1, max_length=20)]
    cc: Recipients = []
    subject: Annotated[str, Field(min_length=1, max_length=300)]
    body: Annotated[str, Field(min_length=1, max_length=20_000)]
    reply_to_thread_id: Annotated[str | None, Field(max_length=64, pattern=r"^[A-Za-z0-9]+$")] = (
        None
    )

    @field_validator("subject")
    @classmethod
    def _subject(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Subject cannot be blank")
        return v


class EmailTaskIn(BaseModel):
    due_date: date | None = None
    priority: Priority | None = None


class ReadStateIn(BaseModel):
    unread: bool = False


class ReadStateOut(BaseModel):
    unread: bool
    # False when the Google connection predates the gmail.modify permission: the change
    # only shows in AutoLife until you reconnect Google.
    synced_to_gmail: bool


class SentEmailOut(BaseModel):
    id: str
    thread_id: str
