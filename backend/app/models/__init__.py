"""Import every model so Base.metadata is complete (Alembic, tests)."""

from app.models.activity import ActivityLog
from app.models.assistant import ActionApproval, Conversation, Memory, Message, ToolExecution
from app.models.auth import Session
from app.models.calendar import CalendarEvent
from app.models.goals import Goal, Habit, HabitLog, Milestone
from app.models.journal import JournalEntry
from app.models.reminders import Notification, Reminder
from app.models.tasks import Subtask, Task
from app.models.user import User, UserPreferences, UserProfile

__all__ = [
    "ActionApproval",
    "ActivityLog",
    "Conversation",
    "Memory",
    "Message",
    "ToolExecution",
    "CalendarEvent",
    "Goal",
    "Habit",
    "HabitLog",
    "JournalEntry",
    "Milestone",
    "Notification",
    "Reminder",
    "Session",
    "Subtask",
    "Task",
    "User",
    "UserPreferences",
    "UserProfile",
]
