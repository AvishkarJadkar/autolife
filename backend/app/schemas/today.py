from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.calendar import FreeSlot, Occurrence
from app.schemas.goals import GoalOut, HabitOut
from app.schemas.reminders import ReminderOut
from app.schemas.tasks import TaskCounts, TaskOut


class TodayOverview(BaseModel):
    date: date
    timezone: str
    generated_at: datetime
    events: list[Occurrence]
    tasks: list[TaskOut]
    task_counts: TaskCounts
    reminders: list[ReminderOut]
    reminders_needing_attention: int
    habits: list[HabitOut]
    goals: list[GoalOut]
    free_slots: list[FreeSlot]
    free_minutes: int
    journaled_today: bool
