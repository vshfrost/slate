"""Сумнівний збіг: роздачу показано, але під її власною назвою."""

from domain.search.relevance import Fit, Work, judge

DUNE = Work(kind="movie", names=("Дюна", "Dune"), year=2021)


def fit(release: str, query: str, work: Work | None = DUNE) -> Fit:
    return judge(release, query=query, work=work, current_year=2026)


def test_name_longer_than_the_work_is_doubtful() -> None:
    assert fit("Дюна Мессія 2021 1080p", "Дюна") == "doubt"


def test_work_the_catalog_does_not_know_is_doubtful() -> None:
    assert fit("Будь-яка роздача 2020 1080p", "Щось своє", None) == "doubt"


def test_guessed_work_keeps_releases_named_like_the_query() -> None:
    guess = Work(kind="movie", names=("12 розгніваних чоловіків",), year=1957)
    assert fit("12 12 12 2012 1080p", "12 12 12", guess) == "doubt"
    assert fit("Black Clover S02E12", "12 12 12", guess) == "other"


def test_series_release_with_the_films_name_is_doubtful() -> None:
    assert fit("Дюна S01 2021 1080p", "Дюна") == "doubt"


TWELVE = Work(kind="tv", names=("12 12 12",), year=2026)


def test_digit_fragment_in_brackets_is_another_work() -> None:
    assert (
        fit("Следствие вели... [12] (2026) WEB-DL 1080p", "12 12 12", TWELVE) == "other"
    )


def test_date_in_brackets_is_another_work() -> None:
    assert (
        fit("Следствие вели... (12.12.2025) WEB-DL 1080p", "12 12 12", TWELVE)
        == "other"
    )


def test_number_after_a_foreign_name_is_another_work() -> None:
    assert fit("Black Clover (12) 1080p", "12 12 12", TWELVE) == "other"


def test_release_named_like_the_query_is_kept() -> None:
    assert (
        fit("12 12 12 / S1E1-6 of 6 [2026, WEB-DL 1080p]", "12 12 12", TWELVE)
        == "match"
    )
    assert fit("12.12.12.S01.2026.1080p", "12 12 12", TWELVE) == "match"
