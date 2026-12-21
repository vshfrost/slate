"""Відбір роздач серіалу: інший серіал і сезон, якого нема в каталозі, — не те."""

import pytest

from domain.search.relevance import Fit, Work, judge

TWELVE = Work(kind="tv", names=("12 12 12",), year=2026, seasons=frozenset({1}))
CLOVER = Work(
    kind="tv",
    names=("Чорна конюшина", "Чёрный клевер", "Black Clover"),
    year=2017,
    seasons=frozenset({1, 2}),
)


def fit(release: str, work: Work, query: str) -> Fit:
    return judge(release, query=query, work=work, current_year=2026)


def test_another_series_is_dropped() -> None:
    assert fit("Black Clover S02E12", TWELVE, "12 12 12") == "other"


@pytest.mark.parametrize(
    "release",
    [
        "Black Clover S03 2019 1080p",
        "Чорна конюшина (Сезон 4) 1080p",
        "Black.Clover.S05E01.720p",
        "Чёрный клевер / 3 сезон 1080p",
    ],
)
def test_season_missing_from_the_catalog_is_dropped(release: str) -> None:
    assert fit(release, CLOVER, "Black Clover") == "other"


@pytest.mark.parametrize(
    "release",
    [
        "Black Clover S01-S04 1080p",
        "Black Clover S02E12 2019 1080p",
        "Чорна конюшина (Сезон 2-3) WEB-DL",
        "Black Clover 1080p",
    ],
)
def test_release_with_a_catalog_season_stays(release: str) -> None:
    assert fit(release, CLOVER, "Black Clover") == "match"


def test_season_named_in_query_is_the_wanted_one() -> None:
    assert fit("Black Clover S01 1080p", CLOVER, "Black Clover S02") == "other"
    assert fit("Black Clover S01-S03 1080p", CLOVER, "Black Clover S02") == "match"


def test_series_release_is_not_the_wanted_film() -> None:
    film = Work(kind="movie", names=("Дюна", "Dune"), year=2021)
    assert fit("Dune Prophecy S01 2021 1080p", film, "Дюна") == "other"
