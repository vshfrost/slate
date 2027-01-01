"""Номер сезону в кінці запиту: «Архів S67» → назва й сезон; число без маркера лишається в назві."""

import pytest

from domain.search.releases import split_season


@pytest.mark.parametrize(
    "query",
    ["Архів 67 сезон", "Архів сезон 67", "Архів S67", "Архів s67"],
)
def test_season_marker_at_the_end_gives_the_title_and_the_number(query: str) -> None:
    assert split_season(query) == ("Архів", 67)


@pytest.mark.parametrize("query", ["1923", "24", "Дюна 2021"])
def test_a_number_without_a_marker_stays_in_the_query(query: str) -> None:
    assert split_season(query) == (query, None)


def test_season_zero_is_recognised() -> None:
    assert split_season("Архів S0") == ("Архів", 0)


def test_season_above_the_real_count_is_recognised_as_is() -> None:
    assert split_season("Архів S146") == ("Архів", 146)


def test_a_title_that_is_itself_a_number_keeps_it_before_the_marker() -> None:
    assert split_season("1923 S2") == ("1923", 2)
