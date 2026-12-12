"""Timezone helpers. All instants are stored in UTC; local dates/times use the user's zone."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(UTC)


def zone(tz: str) -> ZoneInfo:
    return ZoneInfo(tz)


def local_now(tz: str, now: datetime | None = None) -> datetime:
    return (now or utcnow()).astimezone(zone(tz))


def local_today(tz: str, now: datetime | None = None) -> date:
    return local_now(tz, now).date()


def local_to_utc(d: date, t: time, tz: str) -> datetime:
    """Wall-clock date+time in `tz` → aware UTC datetime (DST-correct)."""
    return datetime.combine(d, t, tzinfo=zone(tz)).astimezone(UTC)


def day_bounds_utc(d: date, tz: str) -> tuple[datetime, datetime]:
    """[start, end) of local day `d` in UTC. Handles 23h/25h DST days."""
    start = local_to_utc(d, time.min, tz)
    end = local_to_utc(d + timedelta(days=1), time.min, tz)
    return start, end
