"""RFC 5545 recurrence rules (RRULE), evaluated in local wall-clock time.

Rules are stored as the RRULE body only, e.g. "FREQ=WEEKLY;BYDAY=MO,WE". Expansion happens in the
series' anchor timezone so "every day at 09:00" stays at 09:00 across DST changes.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from dateutil.rrule import DAILY, MONTHLY, WEEKLY, YEARLY, rrule, rrulestr

ALLOWED_FREQS = {DAILY, WEEKLY, MONTHLY, YEARLY}
FORBIDDEN_PARTS = {"DTSTART", "BYHOUR", "BYMINUTE", "BYSECOND"}
MAX_EXPANSION = 2000


class RecurrenceError(ValueError):
    pass


def normalize_rule(rule: str | None) -> str | None:
    """Validate and normalise an RRULE body. Returns None for empty input."""
    if rule is None:
        return None
    rule = rule.strip()
    if rule.upper().startswith("RRULE:"):
        rule = rule[6:]
    if not rule:
        return None
    parts = {}
    for chunk in rule.upper().split(";"):
        if "=" not in chunk:
            raise RecurrenceError(f"Invalid recurrence rule segment: {chunk!r}")
        key, value = chunk.split("=", 1)
        if key in FORBIDDEN_PARTS:
            raise RecurrenceError(f"{key} is not supported in recurrence rules")
        parts[key] = value
    if "FREQ" not in parts:
        raise RecurrenceError("Recurrence rule must include FREQ")
    if "UNTIL" in parts and "COUNT" in parts:
        raise RecurrenceError("Use either UNTIL or COUNT, not both")
    normalized = ";".join(f"{k}={v}" for k, v in parts.items())
    try:
        # ignoretz like _rule(): an UNTIL with a Z suffix is valid and is read as local time.
        parsed = rrulestr(normalized, dtstart=datetime(2000, 1, 1), ignoretz=True)
    except (ValueError, TypeError) as exc:
        raise RecurrenceError(f"Invalid recurrence rule: {exc}") from exc
    if not isinstance(parsed, rrule) or parsed._freq not in ALLOWED_FREQS:
        raise RecurrenceError("Only daily, weekly, monthly or yearly recurrence is supported")
    return normalized


def _rule(rule: str, local_start: datetime) -> rrule:
    # UNTIL in an RRULE may be given with a Z suffix; make dtstart-compatible by stripping tz.
    r = rrulestr(rule, dtstart=local_start.replace(tzinfo=None), ignoretz=True)
    assert isinstance(r, rrule)
    return r


def next_after(rule: str, dtstart: datetime, after: datetime, tz: str) -> datetime | None:
    """First occurrence strictly after `after`. `dtstart`/`after` are aware; result is UTC."""
    z = ZoneInfo(tz)
    local_start = dtstart.astimezone(z)
    local_after = after.astimezone(z).replace(tzinfo=None)
    nxt = _rule(rule, local_start).after(local_after, inc=False)
    if nxt is None:
        return None
    return nxt.replace(tzinfo=z).astimezone(UTC)


def occurrences_between(
    rule: str, dtstart: datetime, start: datetime, end: datetime, tz: str
) -> Iterator[datetime]:
    """Occurrences with start <= occ < end, as aware UTC datetimes."""
    z = ZoneInfo(tz)
    r = _rule(rule, dtstart.astimezone(z))
    # Widen by a day each side to absorb offset differences, then filter exactly in UTC.
    lo = (start.astimezone(z) - timedelta(days=1)).replace(tzinfo=None)
    hi = (end.astimezone(z) + timedelta(days=1)).replace(tzinfo=None)
    for i, occ in enumerate(r.between(lo, hi, inc=True)):
        if i >= MAX_EXPANSION:
            break
        aware = occ.replace(tzinfo=z).astimezone(UTC)
        if start <= aware < end:
            yield aware


def next_date_after(rule: str, anchor: date, after: date) -> date | None:
    """Date-only recurrence (tasks): next date strictly after `after`."""
    r = _rule(rule, datetime.combine(anchor, time.min))
    nxt = r.after(datetime.combine(after, time.max), inc=False)
    return nxt.date() if nxt else None


def last_occurrence(rule: str, dtstart: datetime, tz: str) -> datetime | None:
    """Last occurrence (UTC) for bounded rules (COUNT/UNTIL); None if unbounded."""
    upper = rule.upper()
    if "COUNT=" not in upper and "UNTIL=" not in upper:
        return None
    z = ZoneInfo(tz)
    last = None
    for i, occ in enumerate(_rule(rule, dtstart.astimezone(z))):
        last = occ
        if i >= MAX_EXPANSION * 5:
            return None  # effectively unbounded for range queries
    return last.replace(tzinfo=z).astimezone(UTC) if last else dtstart
