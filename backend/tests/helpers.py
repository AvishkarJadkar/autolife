from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo


def local_today(tz: str) -> date:
    return datetime.now(ZoneInfo(tz)).date()


def iso(d: date, days: int = 0) -> str:
    return (d + timedelta(days=days)).isoformat()
