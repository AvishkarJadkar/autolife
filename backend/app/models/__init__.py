"""Import every model so Base.metadata is complete (Alembic, tests)."""

from app.models.activity import ActivityLog
from app.models.ai_settings import UserAISettings
from app.models.assistant import ActionApproval, Conversation, Memory, Message, ToolExecution
from app.models.auth import Session
from app.models.automation import AutomationRun, AutomationRunStep, AutomationWorkflow
from app.models.calendar import CalendarEvent
from app.models.goals import Goal, Habit, HabitLog, Milestone
from app.models.integrations import ConnectedAccount, OAuthCredential
from app.models.journal import JournalEntry
from app.models.permission import AIToolPermission
from app.models.reminders import Notification, Reminder
from app.models.tasks import Subtask, Task
from app.models.user import User, UserPreferences, UserProfile

__all__ = [
    "AIToolPermission",
    "AutomationRun",
    "AutomationRunStep",
    "AutomationWorkflow",
    "UserAISettings",
    "ActionApproval",
    "ActivityLog",
    "Conversation",
    "Memory",
    "Message",
    "ToolExecution",
    "CalendarEvent",
    "ConnectedAccount",
    "OAuthCredential",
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
