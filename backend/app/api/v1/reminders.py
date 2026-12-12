import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DB, Ctx
from app.schemas.common import OkResponse
from app.schemas.reminders import (
    ReminderCreate,
    ReminderOut,
    ReminderUpdate,
    ReminderView,
    SnoozeRequest,
)
from app.services.reminders import ReminderService

router = APIRouter(prefix="/reminders", tags=["reminders"])


@router.get("", response_model=list[ReminderOut])
async def list_reminders(
    db: DB,
    ctx: Ctx,
    view: ReminderView = "upcoming",
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[ReminderOut]:
    rows = await ReminderService(db, ctx).search(view, limit)
    return [ReminderOut.model_validate(r) for r in rows]


@router.post("", response_model=ReminderOut, status_code=201)
async def create_reminder(body: ReminderCreate, db: DB, ctx: Ctx) -> ReminderOut:
    return ReminderOut.model_validate(await ReminderService(db, ctx).create(body))


@router.get("/{reminder_id}", response_model=ReminderOut)
async def get_reminder(reminder_id: uuid.UUID, db: DB, ctx: Ctx) -> ReminderOut:
    return ReminderOut.model_validate(await ReminderService(db, ctx).get(reminder_id))


@router.patch("/{reminder_id}", response_model=ReminderOut)
async def update_reminder(
    reminder_id: uuid.UUID, body: ReminderUpdate, db: DB, ctx: Ctx
) -> ReminderOut:
    return ReminderOut.model_validate(await ReminderService(db, ctx).update(reminder_id, body))


@router.post("/{reminder_id}/snooze", response_model=ReminderOut)
async def snooze_reminder(
    reminder_id: uuid.UUID, body: SnoozeRequest, db: DB, ctx: Ctx
) -> ReminderOut:
    return ReminderOut.model_validate(await ReminderService(db, ctx).snooze(reminder_id, body))


@router.post("/{reminder_id}/complete", response_model=ReminderOut)
async def complete_reminder(reminder_id: uuid.UUID, db: DB, ctx: Ctx) -> ReminderOut:
    return ReminderOut.model_validate(await ReminderService(db, ctx).complete(reminder_id))


@router.delete("/{reminder_id}", response_model=OkResponse)
async def delete_reminder(reminder_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await ReminderService(db, ctx).delete(reminder_id)
    return OkResponse()
