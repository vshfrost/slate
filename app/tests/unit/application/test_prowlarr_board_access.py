"""Доступ до Prowlarr з борди: дозвіл на браузер, сигнал борди його продовжує, без сигналу він згасає за 3 хв."""

from datetime import timedelta
from itertools import count

import pytest

from application.prowlarr_board.access import BoardAccess
from tests.support.clock import FakeClock


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def access(clock: FakeClock) -> BoardAccess:
    numbers = count(1)
    return BoardAccess(clock, lambda: f"token-{next(numbers)}")


def test_nobody_has_access_before_the_click(access: BoardAccess) -> None:
    assert not access.allows(None)
    assert not access.allows("token-1")


def test_granted_browser_has_access(access: BoardAccess) -> None:
    token = access.grant()
    assert access.allows(token)


def test_other_key_has_no_access(access: BoardAccess) -> None:
    access.grant()
    assert not access.allows("token-2")


def test_closed_access_is_closed(access: BoardAccess) -> None:
    token = access.grant()
    access.revoke(token)
    assert not access.allows(token)


def test_closing_twice_is_fine(access: BoardAccess) -> None:
    token = access.grant()
    access.revoke(token)
    access.revoke(token)
    assert not access.allows(token)


def test_without_signal_access_lasts_just_under_three_minutes(
    access: BoardAccess, clock: FakeClock
) -> None:
    token = access.grant()
    clock.advance(timedelta(minutes=2, seconds=59))
    assert access.allows(token)
    clock.advance(timedelta(seconds=1))
    assert not access.allows(token)


def test_signal_extends_access_by_three_minutes(
    access: BoardAccess, clock: FakeClock
) -> None:
    token = access.grant()
    clock.advance(timedelta(minutes=2))
    assert access.keep(token)
    clock.advance(timedelta(minutes=2, seconds=59))
    assert access.allows(token)


def test_signals_keep_access_open_for_hours(
    access: BoardAccess, clock: FakeClock
) -> None:
    token = access.grant()
    for _ in range(120):
        clock.advance(timedelta(minutes=1))
        assert access.keep(token)
    assert access.allows(token)


def test_signal_after_expiry_does_not_reopen_access(
    access: BoardAccess, clock: FakeClock
) -> None:
    token = access.grant()
    clock.advance(timedelta(minutes=3))
    assert not access.keep(token)
    assert not access.allows(token)


def test_signal_for_unknown_key_is_refused(access: BoardAccess) -> None:
    assert not access.keep("token-9")


def test_each_click_gets_its_own_key(access: BoardAccess) -> None:
    assert access.grant() != access.grant()


def test_closing_one_browser_leaves_the_other_open(access: BoardAccess) -> None:
    first, second = access.grant(), access.grant()
    access.revoke(first)
    assert not access.allows(first)
    assert access.allows(second)


def test_signal_of_one_browser_does_not_extend_the_other(
    access: BoardAccess, clock: FakeClock
) -> None:
    first, second = access.grant(), access.grant()
    clock.advance(timedelta(minutes=2))
    access.keep(first)
    clock.advance(timedelta(minutes=1))
    assert access.allows(first)
    assert not access.allows(second)
