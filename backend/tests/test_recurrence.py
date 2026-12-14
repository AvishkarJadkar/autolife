from datetime import UTC, date, datetime

import pytest

from app.core.recurrence import (
    RecurrenceError,
    next_after,
    next_date_after,
    normalize_rule,
    occurrences_between,
)


def test_normalize_accepts_common_rules():
    assert normalize_rule("RRULE:freq=weekly;byday=mo,we") == "FREQ=WEEKLY;BYDAY=MO,WE"
    assert normalize_rule("") is None
    assert normalize_rule(None) is None
    # UNTIL in UTC (Z suffix) is valid RFC 5545 and must be accepted, like the local form.
    assert (
        normalize_rule("FREQ=WEEKLY;UNTIL=20270301T235959Z") == "FREQ=WEEKLY;UNTIL=20270301T235959Z"
    )
    assert (
        normalize_rule("FREQ=WEEKLY;UNTIL=20270301T235959") == "FREQ=WEEKLY;UNTIL=20270301T235959"
    )


@pytest.mark.parametrize(
    "rule",
    [
        "FREQ=HOURLY",
        "FREQ=MINUTELY",
        "BYDAY=MO",
        "FREQ=DAILY;BYHOUR=3",
        "nonsense",
        "FREQ=DAILY;COUNT=2;UNTIL=20270101",
    ],
)
def test_normalize_rejects_bad_rules(rule):
    with pytest.raises(RecurrenceError):
        normalize_rule(rule)


def test_daily_rule_keeps_wall_clock_time_across_dst():
    # 09:00 New York every day: 13:00 UTC before DST ends (Nov 1 2026), 14:00 UTC after.
    start = datetime(2026, 10, 30, 13, 0, tzinfo=UTC)
    occ = list(
        occurrences_between(
            "FREQ=DAILY",
            start,
            datetime(2026, 10, 30, tzinfo=UTC),
            datetime(2026, 11, 4, tzinfo=UTC),
            "America/New_York",
        )
    )
    assert [o.hour for o in occ] == [13, 13, 14, 14, 14]


def test_next_after_weekly():
    start = datetime(2026, 12, 7, 3, 30, tzinfo=UTC)  # Mon 09:00 Asia/Kolkata
    nxt = next_after(
        "FREQ=WEEKLY;BYDAY=MO", start, datetime(2026, 12, 12, tzinfo=UTC), "Asia/Kolkata"
    )
    assert nxt == datetime(2026, 12, 14, 3, 30, tzinfo=UTC)


def test_next_after_respects_count():
    start = datetime(2026, 1, 1, 9, tzinfo=UTC)
    assert (
        next_after("FREQ=DAILY;COUNT=2", start, datetime(2026, 1, 2, 10, tzinfo=UTC), "UTC") is None
    )


def test_monthly_on_31st_skips_short_months():
    assert next_date_after("FREQ=MONTHLY", date(2027, 1, 31), date(2027, 1, 31)) == date(
        2027, 3, 31
    )


def test_next_date_after_weekdays():
    # Fri 2026-12-11 → next weekday is Mon 2026-12-14
    assert next_date_after(
        "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR", date(2026, 12, 7), date(2026, 12, 11)
    ) == date(2026, 12, 14)
