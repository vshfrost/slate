from uuid import UUID

from domain.works.match import same_work, small_poster_url
from domain.works.work import Work, WorkFacts


def _work(**changes: object) -> Work:
    values: dict[str, object] = {
        "id": UUID(int=1),
        "kind": "movie",
        "title": "Дюна",
        "other_title": "Dune",
        "year": 2021,
    }
    return Work(**{**values, **changes})  # type: ignore[arg-type]


def _facts(**changes: object) -> WorkFacts:
    values: dict[str, object] = {
        "kind": "movie",
        "title": "Дюна",
        "other_title": "Dune",
        "year": 2021,
    }
    return WorkFacts(**{**values, **changes})  # type: ignore[arg-type]


def test_small_poster_is_w185() -> None:
    assert (
        small_poster_url("https://image.tmdb.org/t/p/w500/dune.jpg")
        == "https://image.tmdb.org/t/p/w185/dune.jpg"
    )


def test_url_without_size_stays_as_is() -> None:
    assert (
        small_poster_url("https://img.example/dune.jpg")
        == "https://img.example/dune.jpg"
    )


def test_same_tmdb_id_is_one_work_despite_names() -> None:
    assert same_work(
        _work(tmdb_id=438631), _facts(title="Інше", other_title="", tmdb_id=438631)
    )


def test_different_tmdb_ids_are_two_works_despite_names() -> None:
    assert not same_work(_work(tmdb_id=1), _facts(tmdb_id=2))


def test_without_id_movie_matches_by_name_and_year() -> None:
    assert same_work(_work(), _facts(tmdb_id=438631))


def test_without_id_matches_by_name_in_other_language() -> None:
    assert same_work(
        _work(title="Dune", other_title=""), _facts(title="Дюна", other_title="Dune")
    )


def test_without_id_ignores_case_and_punctuation() -> None:
    assert same_work(
        _work(title="Dune: Part One", other_title=""),
        _facts(title="dune part one", other_title=""),
    )


def test_without_id_other_movie_year_is_other_work() -> None:
    assert not same_work(_work(year=1984), _facts(year=2021))


def test_without_id_series_with_different_season_years_is_one_work() -> None:
    assert same_work(_work(kind="tv", year=2024), _facts(kind="tv", year=2025))


def test_without_id_movie_and_series_are_different_works() -> None:
    assert not same_work(_work(kind="tv"), _facts(kind="movie"))


def test_without_id_and_no_common_name_are_different_works() -> None:
    assert not same_work(_work(), _facts(title="Зовсім інше", other_title="Other"))
