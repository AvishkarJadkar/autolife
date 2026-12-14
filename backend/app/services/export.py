"""Data export: everything Autolife stores about a user, as a ZIP of JSON files.

Built table by table from the metadata, so a new table is exported automatically as long
as it has a user_id column. Secrets are never exported: password hashes, session tokens,
OAuth tokens, encrypted API keys and sync tokens (see EXCLUDED). Soft-deleted rows are
included and keep their deleted_at, because the export shows what is actually stored.
"""

import io
import json
import logging
import re
import uuid
import zipfile
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import Table, select
from sqlalchemy.ext.asyncio import AsyncSession

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.timeutil import utcnow
from app.db.base import Base

logger = logging.getLogger(__name__)

FORMAT_VERSION = 1

# Whole tables that hold only secrets.
SKIP_TABLES = {"oauth_credentials"}
# Columns never exported. search_vector and provider_state are internal derived data.
EXCLUDED: dict[str, set[str]] = {
    "*": {"search_vector"},
    "users": {"password_hash"},
    "sessions": {"token_hash"},
    "user_ai_settings": {"api_key_enc"},
    "connected_accounts": {"calendar_sync_token"},
    "messages": {"provider_state"},
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, uuid.UUID | Decimal):
        return str(value)
    if isinstance(value, bytes):
        return None
    return value


def _columns(table: Table) -> list[str]:
    hidden = EXCLUDED["*"] | EXCLUDED.get(table.name, set())
    return [c.name for c in table.columns if c.name not in hidden]


def user_tables() -> list[Table]:
    return [
        t
        for t in Base.metadata.sorted_tables
        if t.name not in SKIP_TABLES and ("user_id" in t.columns or t.name == "users")
    ]


async def _rows(db: AsyncSession, table: Table, user_id: uuid.UUID) -> list[dict[str, Any]]:
    cols = _columns(table)
    key = table.c.id if table.name == "users" else table.c.user_id
    stmt = select(*(table.c[c] for c in cols)).where(key == user_id)
    order = [c for c in ("created_at", "id") if c in table.c]
    if order:
        stmt = stmt.order_by(*(table.c[c] for c in order))
    result = await db.execute(stmt)
    return [{c: _jsonable(v) for c, v in zip(cols, row, strict=True)} for row in result.all()]


def _slug(text: str, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:60]
    return slug or fallback


def _journal_markdown(entries: list[dict[str, Any]]) -> dict[str, str]:
    files: dict[str, str] = {}
    for e in entries:
        if e.get("deleted_at"):
            continue
        name = f"journal/{e['entry_date']}-{_slug(e.get('title') or '', str(e['id'])[:8])}.md"
        head = f"# {e['title']}\n\n" if e.get("title") else ""
        meta = [f"Date: {e['entry_date']}"]
        if e.get("mood"):
            meta.append(f"Mood: {e['mood']}/5")
        if e.get("tags"):
            meta.append("Tags: " + ", ".join(e["tags"]))
        files[name] = f"{head}{' · '.join(meta)}\n\n{e.get('content') or ''}\n"
    return files


README = """Your Autolife data export
========================

Generated: {generated}

data/<table>.json   Everything Autolife stores about you, one JSON array per table.
                    Times are ISO 8601 (UTC unless the field says otherwise).
                    Rows with a "deleted_at" value were deleted but not yet purged.
journal/*.md        Your journal entries as Markdown files.
manifest.json       What's in this export and how many rows each table has.

Not included, on purpose: your password hash, session tokens, Google access tokens and
the encrypted API key for your own AI model. Email itself stays in Gmail and is not
copied into Autolife, so it isn't part of this export.
"""


async def build_export(db: AsyncSession, user_id: uuid.UUID) -> tuple[bytes, dict[str, int]]:
    """The ZIP file's bytes and the row count per table."""
    generated = utcnow()
    counts: dict[str, int] = {}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        journal: list[dict[str, Any]] = []
        for table in user_tables():
            rows = await _rows(db, table, user_id)
            counts[table.name] = len(rows)
            if table.name == "journal_entries":
                journal = rows
            zf.writestr(f"data/{table.name}.json", json.dumps(rows, ensure_ascii=False, indent=2))
        for name, text in _journal_markdown(journal).items():
            zf.writestr(name, text)
        manifest = {
            "format_version": FORMAT_VERSION,
            "generated_at": generated.isoformat(),
            "user_id": str(user_id),
            "tables": counts,
        }
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        zf.writestr("README.txt", README.format(generated=generated.isoformat(timespec="seconds")))
    logger.info("built export for user %s (%d rows)", user_id, sum(counts.values()))
    return buf.getvalue(), counts
