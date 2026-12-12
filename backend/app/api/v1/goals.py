import uuid
from datetime import date

from fastapi import APIRouter

from app.api.deps import DB, Ctx
from app.schemas.common import OkResponse
from app.schemas.goals import (
    GoalCreate,
    GoalOut,
    GoalStatus,
    GoalUpdate,
    HabitCreate,
    HabitOut,
    HabitUpdate,
    MilestoneCreate,
    MilestoneUpdate,
)
from app.services.goals import GoalService, HabitService

router = APIRouter(tags=["goals"])


async def _one(svc: GoalService, goal) -> GoalOut:
    return (await svc.to_out([goal]))[0]


@router.get("/goals", response_model=list[GoalOut])
async def list_goals(db: DB, ctx: Ctx, status: GoalStatus | None = None) -> list[GoalOut]:
    svc = GoalService(db, ctx)
    return await svc.to_out(await svc.search(status))


@router.post("/goals", response_model=GoalOut, status_code=201)
async def create_goal(body: GoalCreate, db: DB, ctx: Ctx) -> GoalOut:
    svc = GoalService(db, ctx)
    return await _one(svc, await svc.create(body))


@router.get("/goals/{goal_id}", response_model=GoalOut)
async def get_goal(goal_id: uuid.UUID, db: DB, ctx: Ctx) -> GoalOut:
    svc = GoalService(db, ctx)
    return await _one(svc, await svc.get(goal_id))


@router.patch("/goals/{goal_id}", response_model=GoalOut)
async def update_goal(goal_id: uuid.UUID, body: GoalUpdate, db: DB, ctx: Ctx) -> GoalOut:
    svc = GoalService(db, ctx)
    return await _one(svc, await svc.update(goal_id, body))


@router.delete("/goals/{goal_id}", response_model=OkResponse)
async def delete_goal(goal_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await GoalService(db, ctx).delete(goal_id)
    return OkResponse()


@router.post("/goals/{goal_id}/milestones", response_model=GoalOut, status_code=201)
async def add_milestone(goal_id: uuid.UUID, body: MilestoneCreate, db: DB, ctx: Ctx) -> GoalOut:
    svc = GoalService(db, ctx)
    return await _one(svc, await svc.add_milestone(goal_id, body))


@router.patch("/goals/{goal_id}/milestones/{milestone_id}", response_model=GoalOut)
async def update_milestone(
    goal_id: uuid.UUID, milestone_id: uuid.UUID, body: MilestoneUpdate, db: DB, ctx: Ctx
) -> GoalOut:
    svc = GoalService(db, ctx)
    return await _one(svc, await svc.update_milestone(goal_id, milestone_id, body))


@router.delete("/goals/{goal_id}/milestones/{milestone_id}", response_model=GoalOut)
async def delete_milestone(
    goal_id: uuid.UUID, milestone_id: uuid.UUID, db: DB, ctx: Ctx
) -> GoalOut:
    svc = GoalService(db, ctx)
    return await _one(svc, await svc.delete_milestone(goal_id, milestone_id))


@router.get("/habits", response_model=list[HabitOut])
async def list_habits(db: DB, ctx: Ctx, include_archived: bool = False) -> list[HabitOut]:
    svc = HabitService(db, ctx)
    return await svc.to_out(await svc.search(include_archived))


@router.post("/habits", response_model=HabitOut, status_code=201)
async def create_habit(body: HabitCreate, db: DB, ctx: Ctx) -> HabitOut:
    svc = HabitService(db, ctx)
    return (await svc.to_out([await svc.create(body)]))[0]


@router.patch("/habits/{habit_id}", response_model=HabitOut)
async def update_habit(habit_id: uuid.UUID, body: HabitUpdate, db: DB, ctx: Ctx) -> HabitOut:
    svc = HabitService(db, ctx)
    return (await svc.to_out([await svc.update(habit_id, body)]))[0]


@router.delete("/habits/{habit_id}", response_model=OkResponse)
async def delete_habit(habit_id: uuid.UUID, db: DB, ctx: Ctx) -> OkResponse:
    await HabitService(db, ctx).delete(habit_id)
    return OkResponse()


@router.put("/habits/{habit_id}/logs/{day}", response_model=HabitOut)
async def check_habit(habit_id: uuid.UUID, day: date, db: DB, ctx: Ctx) -> HabitOut:
    svc = HabitService(db, ctx)
    return (await svc.to_out([await svc.set_log(habit_id, day, True)]))[0]


@router.delete("/habits/{habit_id}/logs/{day}", response_model=HabitOut)
async def uncheck_habit(habit_id: uuid.UUID, day: date, db: DB, ctx: Ctx) -> HabitOut:
    svc = HabitService(db, ctx)
    return (await svc.to_out([await svc.set_log(habit_id, day, False)]))[0]
