import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DB, Ctx
from app.core.errors import AppError
from app.schemas.calendar import (
    ConflictCheck,
    EventCreate,
    EventOut,
    EventSaveOut,
    EventUpdate,
    ExcludeOccurrence,
    FreeSlotsOut,
    Occurrence,
)
from app.schemas.common import OkResponse
from app.services.calendar import CalendarService

router = APIRouter(prefix="/calendar", tags=["calendar"])


def _aware(dt: datetime, name: str) -> datetime:
    if dt.tzinfo is None:
        raise AppError(f"{name} must include a timezone offset", code="invalid_range")
    return dt


@router.get("/occurrences", response_model=list[Occurrence])
async def list_occurrences(db: DB, ctx: Ctx, start: datetime, end: datetime) -> list[Occurrence]:
    return await CalendarService(db, ctx).occurrences(_aware(start, "start"), _aware(end, "end"))


@router.post("/conflicts", response_model=list[Occurrence])
async def check_conflicts(body: ConflictCheck, db: DB, ctx: Ctx) -> list[Occurrence]:
    return await CalendarService(db, ctx).conflicts(
        body.start_at, body.end_at, body.exclude_event_id
    )


@router.get("/free-slots", response_model=FreeSlotsOut)
async def free_slots(
    db: DB,
    ctx: Ctx,
    day: Annotated[date, Query(alias="date")],
    min_minutes: Annotated[int, Query(ge=5, le=600)] = 30,
) -> FreeSlotsOut:
    ws, we, slots = await CalendarService(db, ctx).free_slots(day, min_minutes)
    return FreeSlotsOut(date=day, window_start=ws, window_end=we, slots=slots)


async def _with_conflicts(svc: CalendarService, event) -> EventSaveOut:
    conflicts = [] if event.all_day else await svc.conflicts(event.start_at, event.end_at, event.id)
    return EventSaveOut(event=EventOut.model_validate(event), conflicts=conflicts)


@router.post("/events", response_model=EventSaveOut, status_code=201)
async def create_event(body: EventCreate, db: DB, ctx: Ctx) -> EventSaveOut:
    svc = CalendarService(db, ctx)
    return await _with_conflicts(svc, await svc.create(body))


@router.get("/events/{event_id}", response_model=EventOut)
async def get_event(event_id: uuid.UUID, db: DB, ctx: Ctx) -> EventOut:
    return EventOut.model_validate(await CalendarService(db, ctx).get(event_id))


@router.patch("/events/{event_id}", response_model=EventSaveOut)
async def update_event(event_id: uuid.UUID, body: EventUpdate, db: DB, ctx: Ctx) -> EventSaveOut:
    svc = CalendarService(db, ctx)
    return await _with_conflicts(svc, await svc.update(event_id, body))


@router.delete("/events/{event_id}", response_model=OkResponse)
async def delete_event(event_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await CalendarService(db, ctx).delete(event_id)
    return OkResponse()


@router.post("/events/{event_id}/exclude", response_model=EventOut)
async def exclude_occurrence(
    event_id: uuid.UUID, body: ExcludeOccurrence, db: DB, ctx: Ctx
) -> EventOut:
    event = await CalendarService(db, ctx).exclude_occurrence(event_id, body.occurrence_start)
    return EventOut.model_validate(event)
