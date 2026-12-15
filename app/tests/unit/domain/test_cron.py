"""Cron: останній слот не пізніше за «зараз», з урахуванням часової зони."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from domain.jobs.cron import CronSchedule
from domain.shared.errors import InvalidValue

PLUS_2 = timezone(timedelta(hours=2))


def utc(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def test_every_15_minutes_slot_is_quarter_start() -> None:
    cron = CronSchedule.parse("*/15 * * * *")
    assert cron.latest_slot(utc(2026, 1, 15, 10, 7), UTC) == utc(2026, 1, 15, 10, 0)


def test_slot_moment_is_itself_a_slot() -> None:
    cron = CronSchedule.parse("*/15 * * * *")
    assert cron.latest_slot(utc(2026, 1, 15, 10, 15), UTC) == utc(2026, 1, 15, 10, 15)


def test_daily_at_9_in_plus_2_is_07_utc() -> None:
    cron = CronSchedule.parse("0 9 * * *")
    assert cron.latest_slot(utc(2026, 1, 15, 8, 0), PLUS_2) == utc(2026, 1, 15, 7, 0)


def test_before_todays_slot_yesterdays_is_taken() -> None:
    cron = CronSchedule.parse("0 9 * * *")
    assert cron.latest_slot(utc(2026, 1, 15, 6, 59), PLUS_2) == utc(2026, 1, 14, 7, 0)


def test_range_with_step_on_weekdays() -> None:
    cron = CronSchedule.parse("0 9-17/4 * * 1-5")
    # 2026-01-17 субота; останній слот — п'ятниця 2026-01-16 17:00
    assert cron.latest_slot(utc(2026, 1, 17, 12, 0), UTC) == utc(2026, 1, 16, 17, 0)


def test_list_of_minutes() -> None:
    cron = CronSchedule.parse("5,50 * * * *")
    assert cron.latest_slot(utc(2026, 1, 15, 10, 40), UTC) == utc(2026, 1, 15, 10, 5)


def test_seven_in_weekday_means_sunday() -> None:
    cron = CronSchedule.parse("0 12 * * 7")
    # 2026-01-18 неділя
    assert cron.latest_slot(utc(2026, 1, 20, 0, 0), UTC) == utc(2026, 1, 18, 12, 0)


def test_day_of_month_and_weekday_combine_as_or() -> None:
    cron = CronSchedule.parse("0 0 13 * 5")
    # 2026-01-13 вівторок (день місяця); 2026-01-16 п'ятниця (день тижня)
    assert cron.latest_slot(utc(2026, 1, 15, 0, 0), UTC) == utc(2026, 1, 13, 0, 0)
    assert cron.latest_slot(utc(2026, 1, 16, 1, 0), UTC) == utc(2026, 1, 16, 0, 0)


def test_feb_29_finds_slot_in_leap_year() -> None:
    cron = CronSchedule.parse("0 0 29 2 *")
    assert cron.latest_slot(utc(2026, 6, 1, 0, 0), UTC) == utc(2024, 2, 29, 0, 0)


@pytest.mark.parametrize(
    "expression",
    [
        "61 * * * *",
        "* 24 * * *",
        "* * 0 * *",
        "* * * 13 *",
        "* * * * 8",
        "* * *",
        "* * * * * *",
        "a * * * *",
        "*/0 * * * *",
        "5-3 * * * *",
        "",
    ],
)
def test_invalid_expression_is_rejected(expression: str) -> None:
    with pytest.raises(InvalidValue):
        CronSchedule.parse(expression)
