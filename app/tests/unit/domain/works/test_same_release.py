"""Стрім зі старого TorrServer і запис історії — одна роздача: назва, рік і розмір."""

import pytest

from domain.works.match import same_release

GB = 1024**3
TORRENT = "Дюна / Dune (2021) WEB-DL 2160p"


def _same(
    *,
    torrent: str = TORRENT,
    torrent_size: float = 18.4,
    record: str = "Дюна / Dune (2021)",
    original: str = "Дюна / Dune",
    record_size: float | None = 18.4,
) -> bool:
    return same_release(
        torrent,
        round(torrent_size * GB),
        record,
        original,
        None if record_size is None else round(record_size * GB),
    )


def test_same_name_year_and_size_is_one_release() -> None:
    assert _same()


@pytest.mark.parametrize("torrent_size", [18.31, 18.49])
def test_size_within_a_tenth_of_a_gigabyte_is_the_same(torrent_size: float) -> None:
    # Старий агент записував розмір з одним знаком після крапки.
    assert _same(torrent_size=torrent_size)


@pytest.mark.parametrize("torrent_size", [18.25, 18.55, 9.1])
def test_other_size_is_another_release(torrent_size: float) -> None:
    assert not _same(torrent_size=torrent_size)


def test_record_without_size_matches_nothing() -> None:
    assert not _same(record_size=None)


def test_one_of_two_names_is_enough() -> None:
    assert _same(torrent="Dune.2021.2160p.WEB-DL")


def test_other_name_is_another_release() -> None:
    assert not _same(torrent="Arrival (2021) 2160p")


def test_other_year_is_another_release() -> None:
    assert not _same(torrent="Дюна / Dune (1984) 2160p")


def test_torrent_without_year_is_matched_by_name_and_size() -> None:
    assert _same(torrent="Дюна / Dune 2160p")


def test_other_season_is_another_release() -> None:
    assert not _same(
        torrent="Розрив / Severance · S02 · 2025",
        record="Severance / Розрив (Сезон 1) (2025)",
        original="Severance / Розрив (Сезон 1)",
    )


def test_title_in_the_slate_format_matches_the_release_name_of_the_record() -> None:
    assert _same(
        torrent="Розрив / Severance · S02 · 2025 · 1080p · WEB-DL · UA",
        record="Severance / Розрив (Сезон 2, серії 1-5 з 10) [2025] (2025)",
        original="Severance / Розрив (Сезон 2, серії 1-5 з 10) [2025]",
    )
