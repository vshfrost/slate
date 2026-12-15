"""Політика повторів: пауза зростає, спроби обмежені."""

from datetime import timedelta

from domain.jobs.retry import RetryPolicy

POLICY = RetryPolicy(
    max_attempts=4, base_delay=timedelta(seconds=10), max_delay=timedelta(seconds=35)
)


def test_delay_after_first_attempt_is_base() -> None:
    assert POLICY.next_delay(1) == timedelta(seconds=10)


def test_delay_doubles_with_each_attempt() -> None:
    assert POLICY.next_delay(2) == timedelta(seconds=20)


def test_delay_is_capped() -> None:
    assert POLICY.next_delay(3) == timedelta(seconds=35)


def test_no_retry_after_last_attempt() -> None:
    assert POLICY.next_delay(4) is None
