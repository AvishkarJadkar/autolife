"""Automation engine: built-in multi-step workflows run by the background worker."""

# Importing these registers the built-in workflows and the automation-only actions.
from app.automation import goal_planning as _goal_planning  # noqa: F401
from app.automation import tools as _tools  # noqa: F401
from app.automation import workflows as _workflows  # noqa: F401
