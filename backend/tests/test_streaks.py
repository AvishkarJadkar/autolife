from datetime import date, timedelta

from app.services.streaks import best_daily_streak, daily_streak, week_start, weekly_streak

T = date(2030, 6, 12)  # a Wednesday


def days(*offsets: int) -> set[date]:
    return {T - timedelta(days=o) for o in offsets}


def test_daily_streak_counts_back_from_today():
    assert daily_streak(days(0, 1, 2), T) == 3
    assert daily_streak(days(1, 2), T) == 2  # today not done yet doesn't break it
    assert daily_streak(days(0, 2, 3), T) == 1
    assert daily_streak(set(), T) == 0
    assert daily_streak(days(2, 3), T) == 0


def test_best_daily_streak():
    assert best_daily_streak(days(0, 1, 5, 6, 7, 8)) == 4
    assert best_daily_streak(set()) == 0


def test_week_start():
    assert week_start(T, 0) == date(2030, 6, 10)  # Monday
    assert week_start(T, 6) == date(2030, 6, 9)  # Sunday


def test_weekly_streak():
    # Target 2/week, Monday weeks. This week: 1 (in progress). Last two weeks: 2 each.
    done = {
        date(2030, 6, 10),
        date(2030, 6, 3),
        date(2030, 6, 5),
        date(2030, 5, 27),
        date(2030, 5, 28),
    }
    assert weekly_streak(done, T, 2, 0) == 2
    done.add(date(2030, 6, 11))  # this week now meets target
    assert weekly_streak(done, T, 2, 0) == 3
    assert weekly_streak({date(2030, 5, 27)}, T, 1, 0) == 0  # gap last week
