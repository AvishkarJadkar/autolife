from fastapi import APIRouter

from app.api.deps import DB, Ctx
from app.schemas.today import TodayOverview
from app.services.today import build_today

router = APIRouter(tags=["today"])


@router.get("/today", response_model=TodayOverview)
async def today(db: DB, ctx: Ctx) -> TodayOverview:
    return await build_today(db, ctx)
