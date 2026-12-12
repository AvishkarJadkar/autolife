import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app.api.deps import DB, Ctx
from app.schemas.memory import MemoryCreate, MemoryKind, MemoryList, MemoryOut, MemoryUpdate
from app.services.memory import MemoryService

router = APIRouter(prefix="/memories", tags=["memory"])


@router.get("", response_model=MemoryList)
async def list_memories(
    db: DB,
    ctx: Ctx,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status: Literal["active", "proposed"] | None = None,
    kind: MemoryKind | None = None,
) -> MemoryList:
    svc = MemoryService(db, ctx)
    items = await svc.search(q, status, kind)
    return MemoryList(
        items=[MemoryOut.model_validate(m) for m in items],
        proposed_count=await svc.proposed_count(),
    )


@router.post("", response_model=MemoryOut, status_code=201)
async def create_memory(db: DB, ctx: Ctx, body: MemoryCreate) -> MemoryOut:
    mem, _ = await MemoryService(db, ctx).create(body)
    return MemoryOut.model_validate(mem)


@router.patch("/{memory_id}", response_model=MemoryOut)
async def update_memory(db: DB, ctx: Ctx, memory_id: uuid.UUID, body: MemoryUpdate) -> MemoryOut:
    return MemoryOut.model_validate(await MemoryService(db, ctx).update(memory_id, body))


@router.post("/{memory_id}/confirm", response_model=MemoryOut)
async def confirm_memory(db: DB, ctx: Ctx, memory_id: uuid.UUID) -> MemoryOut:
    return MemoryOut.model_validate(await MemoryService(db, ctx).confirm(memory_id))


@router.delete("/{memory_id}", status_code=204)
async def delete_memory(db: DB, ctx: Ctx, memory_id: uuid.UUID) -> Response:
    await MemoryService(db, ctx).delete(memory_id)
    return Response(status_code=204)


@router.delete("", status_code=204)
async def delete_all_memories(db: DB, ctx: Ctx) -> Response:
    await MemoryService(db, ctx).delete_all()
    return Response(status_code=204)
