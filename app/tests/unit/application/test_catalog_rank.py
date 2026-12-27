"""Порядок тайтлів каталогу: рік із запиту, точна назва, назва, що з неї починається."""

from application.board.catalog_search import rank_titles
from application.ports.media import TitleMatch


def title(name: str, tmdb_id: int, year: int | None = None) -> TitleMatch:
    return TitleMatch(tmdb_id=tmdb_id, kind="movie", title=name, year=year)


def ids(found: list[TitleMatch]) -> list[int]:
    return [match.tmdb_id for match in found]


def test_exact_name_goes_before_a_longer_one() -> None:
    found = [title("Дюна: Частина друга", 1), title("Дюна", 2)]
    assert ids(rank_titles("Дюна", None, found)) == [2, 1]


def test_exact_name_ignores_case() -> None:
    found = [title("Dune: Part Two", 1), title("DUNE", 2)]
    assert ids(rank_titles("dune", None, found)) == [2, 1]


def test_name_that_starts_with_the_query_goes_before_a_looser_match() -> None:
    found = [title("Місто Дюна", 1), title("Дюна: Пророцтво", 2)]
    assert ids(rank_titles("Дюна", None, found)) == [2, 1]


def test_year_from_the_query_goes_first_even_before_an_exact_name() -> None:
    found = [title("Дюна", 1, 1984), title("Дюна: Частина друга", 2, 2024)]
    assert ids(rank_titles("Дюна", 2024, found)) == [2, 1]


def test_equal_matches_keep_the_catalog_order() -> None:
    found = [title("Дюна", 1, 2021), title("Дюна", 2, 1984), title("Дюна", 3, 1992)]
    assert ids(rank_titles("Дюна", None, found)) == [1, 2, 3]


def test_year_that_nobody_has_changes_nothing() -> None:
    found = [title("Дюна: Пророцтво", 1, 2024), title("Дюна", 2, 2021)]
    assert ids(rank_titles("Дюна", 1999, found)) == [2, 1]


def test_nothing_found_is_an_empty_list() -> None:
    assert rank_titles("Дюна", None, []) == []
