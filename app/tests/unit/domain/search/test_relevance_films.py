"""Відбір роздач фільму: інша частина й інший рік — не той твір."""

import pytest

from domain.search.relevance import Fit, Work, judge

DUNE_TWO = Work(
    kind="movie",
    names=("Дюна: Частина друга", "Дюна: Часть вторая", "Dune: Part Two"),
    year=2024,
)
PARASITE = Work(
    kind="movie", names=("Паразити", "Паразиты", "Parasite", "기생충"), year=2019
)


def fit(release: str, work: Work, query: str) -> Fit:
    return judge(release, query=query, work=work, current_year=2026)


@pytest.mark.parametrize(
    "release",
    [
        "Дюна / Dune: Part One (2024) 1080p",
        "Дюна: Частина третя 2024 2160p WEB-DL",
        "Dune Part Three 2024 1080p",
        "Дюна 3 2024 1080p",
    ],
)
def test_other_part_is_another_work(release: str) -> None:
    assert fit(release, DUNE_TWO, "Дюна 2") == "other"


@pytest.mark.parametrize(
    "release",
    ["Паразити 1982 1080p BDRip", "Паразиты / Parasite (2003) DVDRip"],
)
def test_other_year_is_another_work(release: str) -> None:
    assert fit(release, PARASITE, "Паразити") == "other"


@pytest.mark.parametrize(
    "release",
    [
        "Паразити (2019) 2160p UHD",
        "Паразиты / Gisaengchung (2019) BDRemux",
        "Parasite.2019.1080p.BluRay.x264",
        "기생충 2019 1080p",
        "[Toloka] Паразити / Parasite [2019, BDRip 1080p] Ukr",
    ],
)
def test_any_known_name_of_the_work_matches(release: str) -> None:
    assert fit(release, PARASITE, "Паразити") == "match"


def test_release_without_year_matches_by_name() -> None:
    assert fit("Паразити BDRip 1080p", PARASITE, "Паразити") == "match"


@pytest.mark.parametrize(
    ("release", "expected"),
    [
        ("Дюна 2 (2024) 1080p", "match"),
        ("Дюна: Частина друга / Dune: Part Two 2024", "match"),
        ("Дюна: Частина 2 (2024)", "match"),
        ("Dune Part 2 2024 2160p", "match"),
        ("Dune II 2024 1080p", "match"),
    ],
)
def test_part_written_differently_is_the_same_part(
    release: str, expected: Fit
) -> None:
    assert fit(release, DUNE_TWO, "Дюна 2") == expected


def test_year_named_in_query_wins_over_the_picked_work() -> None:
    assert fit("Паразити 2019 1080p", PARASITE, "Паразити 1982") == "other"
    assert fit("Паразити 1982 1080p", PARASITE, "Паразити 1982") == "doubt"


def test_unrelated_name_is_another_work() -> None:
    assert fit("Начало / Inception 2019 1080p", PARASITE, "Паразити") == "other"
