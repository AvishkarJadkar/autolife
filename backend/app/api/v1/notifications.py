import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import StreamingResponse
from redis.exceptions import RedisError

from app.api.deps import DB, AppSettings, Ctx
from app.core.errors import AuthenticationError
from app.core.redis import get_redis
from app.db.session import session_scope
from app.schemas.common import OkResponse
from app.schemas.reminders import NotificationList, NotificationOut
from app.services.auth import AuthService
from app.services.realtime import channel
from app.services.reminders import NotificationService

router = APIRouter(prefix="/notifications", tags=["notifications"])
logger = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 20


@router.get("", response_model=NotificationList)
async def list_notifications(
    db: DB,
    ctx: Ctx,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> NotificationList:
    items, unread = await NotificationService(db, ctx).search(unread_only, limit)
    return NotificationList(
        items=[NotificationOut.model_validate(n) for n in items], unread_count=unread
    )


@router.post("/read-all", response_model=OkResponse)
async def read_all(db: DB, ctx: Ctx) -> OkResponse:
    await NotificationService(db, ctx).mark_all_read()
    return OkResponse()


@router.post("/{notification_id}/read", response_model=OkResponse)
async def read_one(notification_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await NotificationService(db, ctx).mark_read(notification_id)
    return OkResponse()


@router.get("/stream")
async def stream(request: Request, settings: AppSettings) -> StreamingResponse:
    """Server-Sent Events: pushes new notifications as they are created.

    Authenticates with a short-lived DB session so a long-lived stream doesn't pin a
    database connection.
    """
    token = request.cookies.get(settings.session_cookie_name)
    if not token:
        raise AuthenticationError("Not signed in")
    async with session_scope(system=True) as db:  # session-cookie lookup, before a user
        resolved = await AuthService(db, settings).resolve(token)
    if resolved is None:
        raise AuthenticationError("Your session has expired. Please sign in again.")
    user_id = resolved[0].id

    async def events() -> AsyncIterator[str]:
        pubsub = get_redis().pubsub()
        try:
            await pubsub.subscribe(channel(user_id))
            yield "retry: 5000\n\n"
            while not await request.is_disconnected():
                msg = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=HEARTBEAT_SECONDS
                )
                if msg is None:
                    yield ": ping\n\n"
                    continue
                try:
                    payload = json.loads(msg["data"])
                except (TypeError, ValueError):
                    logger.warning("dropping malformed realtime message")
                    continue
                yield f"event: {payload['event']}\ndata: {json.dumps(payload['data'])}\n\n"
        except RedisError as exc:
            logger.error("notification stream lost redis connection: %s", exc)
        except asyncio.CancelledError:
            pass
        finally:
            try:
                await pubsub.unsubscribe()
                await pubsub.aclose()
            except RedisError:
                logger.debug("pubsub cleanup failed", exc_info=True)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
