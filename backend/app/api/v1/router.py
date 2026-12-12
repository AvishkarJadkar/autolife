from fastapi import APIRouter

from app.api.v1 import (
    assistant,
    auth,
    calendar,
    goals,
    health,
    journal,
    me,
    memory,
    notifications,
    reminders,
    tasks,
    today,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(tasks.router)
api_router.include_router(reminders.router)
api_router.include_router(notifications.router)
api_router.include_router(calendar.router)
api_router.include_router(journal.router)
api_router.include_router(goals.router)
api_router.include_router(today.router)
api_router.include_router(assistant.router)
api_router.include_router(memory.router)
