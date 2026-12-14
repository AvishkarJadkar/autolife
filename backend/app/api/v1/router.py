from fastapi import APIRouter

from app.api.v1 import (
    ai_settings,
    assistant,
    auth,
    automations,
    calendar,
    email,
    goals,
    health,
    integrations,
    journal,
    me,
    memory,
    notifications,
    permissions,
    reminders,
    tasks,
    today,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(me.router)
api_router.include_router(ai_settings.router)
api_router.include_router(tasks.router)
api_router.include_router(reminders.router)
api_router.include_router(notifications.router)
api_router.include_router(calendar.router)
api_router.include_router(journal.router)
api_router.include_router(goals.router)
api_router.include_router(today.router)
api_router.include_router(assistant.router)
api_router.include_router(memory.router)
api_router.include_router(integrations.router)
api_router.include_router(email.router)
api_router.include_router(automations.router)
api_router.include_router(permissions.router)
