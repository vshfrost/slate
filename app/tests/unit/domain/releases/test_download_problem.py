"""Коли скачування вважається зупиненим: помилка, зниклі файли, відсутність даних."""

import pytest

from domain.releases.download_problem import (
    Problem,
    TorrentState,
    problem_of,
)

HALF_AN_HOUR = 1800
LONG = 7200


def test_error_state_is_error() -> None:
    found = problem_of(TorrentState.ERROR, progress=0.4, speed=0, idle_seconds=None)
    assert found is Problem.ERROR


def test_error_is_reported_even_while_data_flows() -> None:
    found = problem_of(
        TorrentState.ERROR, progress=0.4, speed=5_000_000, idle_seconds=0
    )
    assert found is Problem.ERROR


def test_missing_files_of_unfinished_torrent_is_missing() -> None:
    found = problem_of(
        TorrentState.MISSING_FILES, progress=0.4, speed=0, idle_seconds=None
    )
    assert found is Problem.MISSING


def test_missing_files_of_finished_torrent_is_missing_not_done() -> None:
    found = problem_of(
        TorrentState.MISSING_FILES, progress=1.0, speed=0, idle_seconds=None
    )
    assert found is Problem.MISSING


def test_no_data_for_thirty_one_minutes_is_stalled() -> None:
    found = problem_of(
        TorrentState.ACTIVE, progress=0.4, speed=0, idle_seconds=HALF_AN_HOUR + 1
    )
    assert found is Problem.STALLED


def test_no_data_for_exactly_thirty_minutes_is_not_yet_stalled() -> None:
    found = problem_of(
        TorrentState.ACTIVE, progress=0.4, speed=0, idle_seconds=HALF_AN_HOUR
    )
    assert found is None


def test_data_flowing_is_not_stalled_whatever_the_idle_time() -> None:
    found = problem_of(TorrentState.ACTIVE, progress=0.4, speed=1024, idle_seconds=LONG)
    assert found is None


def test_unknown_idle_time_is_not_stalled() -> None:
    found = problem_of(TorrentState.ACTIVE, progress=0.4, speed=0, idle_seconds=None)
    assert found is None


def test_finished_file_without_data_is_not_stalled() -> None:
    found = problem_of(TorrentState.ACTIVE, progress=1.0, speed=0, idle_seconds=LONG)
    assert found is None


@pytest.mark.parametrize(
    "state",
    [
        TorrentState.PAUSED,
        TorrentState.QUEUED,
        TorrentState.CHECKING,
        TorrentState.OTHER,
    ],
)
def test_pause_queue_and_checking_are_not_problems(state: TorrentState) -> None:
    assert problem_of(state, progress=0.4, speed=0, idle_seconds=LONG) is None


def test_reasons_are_told_in_plain_words() -> None:
    assert Problem.ERROR.reason == "qBittorrent повідомив про помилку торента"
    assert Problem.MISSING.reason == "файли зникли з диска"
    assert Problem.STALLED.reason == "нема даних понад 30 хв"
