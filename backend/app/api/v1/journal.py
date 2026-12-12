import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DB, Ctx
from app.schemas.common import OkResponse, Page
from app.schemas.journal import JournalCreate, JournalOut, JournalStats, JournalUpdate
from app.services.journal import JournalQuery, JournalService

router = APIRouter(prefix="/journal", tags=["journal"])


@router.get("", response_model=Page[JournalOut])
async def list_entries(
    db: DB,
    ctx: Ctx,
    q: Annotated[str | None, Query(max_length=200)] = None,
    tag: Annotated[str | None, Query(max_length=40)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[JournalOut]:
    rows, total = await JournalService(db, ctx).search(
        JournalQuery(q, tag, date_from, date_to, limit, offset)
    )
    return Page(items=[JournalOut.model_validate(r) for r in rows], total=total)


@router.get("/tags", response_model=list[str])
async def journal_tags(db: DB, ctx: Ctx) -> list[str]:
    return await JournalService(db, ctx).tags()


@router.get("/stats", response_model=JournalStats)
async def journal_stats(
    db: DB, ctx: Ctx, days: Annotated[int, Query(ge=7, le=365)] = 30
) -> JournalStats:
    return await JournalService(db, ctx).stats(days)


@router.post("", response_model=JournalOut, status_code=201)
async def create_entry(body: JournalCreate, db: DB, ctx: Ctx) -> JournalOut:
    return JournalOut.model_validate(await JournalService(db, ctx).create(body))


@router.get("/{entry_id}", response_model=JournalOut)
async def get_entry(entry_id: uuid.UUID, db: DB, ctx: Ctx) -> JournalOut:
    return JournalOut.model_validate(await JournalService(db, ctx).get(entry_id))


@router.patch("/{entry_id}", response_model=JournalOut)
async def update_entry(entry_id: uuid.UUID, body: JournalUpdate, db: DB, ctx: Ctx) -> JournalOut:
    return JournalOut.model_validate(await JournalService(db, ctx).update(entry_id, body))


@router.delete("/{entry_id}", response_model=OkResponse)
async def delete_entry(entry_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await JournalService(db, ctx).delete(entry_id)
    return OkResponse()
