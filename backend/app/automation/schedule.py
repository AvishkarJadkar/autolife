"""Weekly schedules ("these weekdays at HH:MM in my timezone") and their next run time."""

from datetime import date, datetime, time, timedelta
from typing import Any

from app.core.timeutil import zone

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def parse_time(value: str) -> time:
    hh, mm = value.split(":")
    return time(int(hh), int(mm))


def next_run(schedule: dict[str, Any], tz: str, after: datetime) -> datetime | None:
    """The first matching local time strictly after `after`, as an aware UTC-comparable datetime.
    Handles DST: a wall time that doesn't exist that day is shifted by zoneinfo's fold rules."""
    weekdays = sorted(set(schedule.get("weekdays") or []))
    if not weekdays or not schedule.get("time"):
        return None
    at = parse_time(schedule["time"])
    z = zone(tz)
    local_after = after.astimezone(z)
    day: date = local_after.date()
    for _ in range(8):
        if day.weekday() in weekdays:
            candidate = datetime.combine(day, at, tzinfo=z)
            if candidate > local_after:
                return candidate
        day += timedelta(days=1)
    return None


def describe(schedule: dict[str, Any]) -> str:
    weekdays = sorted(set(schedule.get("weekdays") or []))
    if not weekdays or not schedule.get("time"):
        return "Not scheduled"
    if weekdays == list(range(7)):
        days = "Every day"
    elif weekdays == list(range(5)):
        days = "Weekdays"
    elif len(weekdays) == 1:
        days = f"Every {WEEKDAY_NAMES[weekdays[0]]}"
    else:
        days = ", ".join(WEEKDAY_NAMES[d] for d in weekdays)
    return f"{days} at {schedule['time']}"
