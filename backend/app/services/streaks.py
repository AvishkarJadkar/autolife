"""Pure streak maths for habits and journaling (unit-tested without a database)."""

from collections import Counter
from datetime import date, timedelta


def daily_streak(done: set[date], today: date) -> int:
    """Consecutive days ending today — or yesterday, if today isn't done yet."""
    day = today if today in done else today - timedelta(days=1)
    streak = 0
    while day in done:
        streak += 1
        day -= timedelta(days=1)
    return streak


def week_start(d: date, week_starts_on: int) -> date:
    """week_starts_on: 0 = Monday … 6 = Sunday."""
    return d - timedelta(days=(d.weekday() - week_starts_on) % 7)


def weekly_streak(done: set[date], today: date, target: int, week_starts_on: int) -> int:
    """Consecutive weeks meeting `target`. The current week only counts once it's met,
    and an unfinished current week doesn't break the streak."""
    per_week = Counter(week_start(d, week_starts_on) for d in done)
    week = week_start(today, week_starts_on)
    if per_week[week] < target:
        week -= timedelta(days=7)
    streak = 0
    while per_week[week] >= target:
        streak += 1
        week -= timedelta(days=7)
    return streak


def best_daily_streak(done: set[date]) -> int:
    best = run = 0
    prev: date | None = None
    for d in sorted(done):
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    return best
