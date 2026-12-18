"""Вибір результату Jellyfin, постер w500 і рік випуску."""

from domain.search.catalog_pick import (
    RemoteTitle,
    pick_title,
    poster_url,
    release_year,
)


def movie(name: str, tmdb_id: int | None = 1) -> RemoteTitle:
    return RemoteTitle(name=name, kind="movie", tmdb_id=tmdb_id)


def show(name: str, tmdb_id: int | None = 2) -> RemoteTitle:
    return RemoteTitle(name=name, kind="tv", tmdb_id=tmdb_id)


def test_exact_name_wins_over_an_earlier_partial_one() -> None:
    first, exact = movie("Дюна: Частина друга", 10), movie("Дюна", 11)
    assert pick_title("Дюна", [first, exact], []) == exact


def test_exact_name_ignores_case() -> None:
    first, exact = movie("The Last of Us Part II", 10), show("THE LAST OF US", 11)
    assert pick_title("the last of us", [first], [exact]) == exact


def test_exact_movie_goes_before_exact_series() -> None:
    film, serial = movie("Fallout", 20), show("Fallout", 21)
    assert pick_title("Fallout", [film], [serial]) == film


def test_exact_series_wins_over_a_partial_movie() -> None:
    film, serial = movie("Fallout Shelter", 20), show("Fallout", 21)
    assert pick_title("Fallout", [film], [serial]) == serial


def test_no_exact_name_takes_the_first_movie() -> None:
    first, second = movie("Dune: Part One", 30), movie("Dune: Part Two", 31)
    assert pick_title("Dune", [first, second], [show("Dune: Prophecy", 32)]) == first


def test_no_exact_name_and_no_movies_takes_the_first_series() -> None:
    first, second = show("Dune: Prophecy", 40), show("Dune Sisterhood", 41)
    assert pick_title("Dune", [], [first, second]) == first


def test_a_result_without_tmdb_id_is_skipped() -> None:
    nameless, usable = movie("Дюна", None), movie("Дюна 1984", 50)
    assert pick_title("Дюна", [nameless, usable], []) == usable


def test_nothing_found_is_none() -> None:
    assert pick_title("Дюна", [], []) is None
    assert pick_title("Дюна", [movie("Дюна", None)], []) is None


def test_poster_original_becomes_w500() -> None:
    original = "https://image.tmdb.org/t/p/original/dune.jpg"
    assert poster_url(original) == "https://image.tmdb.org/t/p/w500/dune.jpg"


def test_poster_of_another_host_is_kept() -> None:
    assert poster_url("https://img.example/dune.jpg") == "https://img.example/dune.jpg"


def test_missing_poster_is_none() -> None:
    assert poster_url(None) is None
    assert poster_url("") is None


def test_year_is_the_production_year() -> None:
    assert release_year(2021, "2022-05-05T00:00:00.0000000Z") == 2021


def test_series_without_production_year_takes_the_premiere_year() -> None:
    assert release_year(None, "2023-01-15T00:00:00.0000000Z") == 2023


def test_year_is_unknown_without_both() -> None:
    assert release_year(None, "") is None
    assert release_year(None, "soon") is None
