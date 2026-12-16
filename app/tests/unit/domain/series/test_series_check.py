"""Визначення неповного серіалу (analyze_series): кількість серій з назви, файлів торента й підробленого TMDB."""

from collections.abc import Callable

from domain.series.series_check import (
    COMPLETE,
    INCOMPLETE,
    NOT_SERIES,
    UNKNOWN,
    SeriesInfo,
    SeriesStatus,
    analyze_series,
)

MOVIE = 2000
TV = 5000
KINOZAL = "S1E1-5 - 2026  MVO (LostFilm), Sub WEBDL - RUSSIAN"


def eps(n: int, season: int = 1) -> list[str]:
    return [f"Show.S{season:02d}E{i:02d}.1080p.mkv" for i in range(1, n + 1)]


def tmdb_says(n: int) -> Callable[[str, int], int | None]:
    """Підроблений TMDB: у сезоні рівно n серій."""
    return lambda _name, _season: n


def tmdb_unknown(_name: str, _season: int) -> int | None:
    return None


def tmdb_must_not_be_called(_name: str, _season: int) -> int | None:
    raise AssertionError("TMDB не мав викликатись: у назві є «з N»")


def outcome(info: SeriesInfo) -> tuple[bool, int | None, int | None, SeriesStatus]:
    return (info.is_series, info.have, info.total, info.status)


def from_title(title: str, have: int) -> SeriesInfo:
    return analyze_series(title, TV, eps(have), tmdb_must_not_be_called)


def test_ukrainian_range_of_total_is_incomplete() -> None:
    info = from_title("Серіал / Show (2024) Серії 1-5 з 10 [WEB-DL 1080p]", 5)
    assert outcome(info) == (True, 5, 10, INCOMPLETE)


def test_russian_bracket_range() -> None:
    info = from_title("Сериал / Show (2023) [1-8 из 12] WEB-DL", 8)
    assert outcome(info) == (True, 8, 12, INCOMPLETE)


def test_sxxexx_range_of_total() -> None:
    assert outcome(from_title("Show S01E01-05 of 10 1080p", 5)) == (
        True,
        5,
        10,
        INCOMPLETE,
    )


def test_ukrainian_range_with_word_after_numbers() -> None:
    assert outcome(from_title("Шоу (2022) 1-8 серія з 12 UKR", 8)) == (
        True,
        8,
        12,
        INCOMPLETE,
    )


def test_season_prefix_and_full_range_is_complete() -> None:
    info = from_title("Шоу Сезон 1, серії 1-10 з 10 [1080p]", 10)
    assert outcome(info) == (True, 10, 10, COMPLETE)


def test_season_number_is_not_taken_for_episode_count() -> None:
    info = from_title("Шоу Сезон 2 з 3, серії 1-4 з 8", 4)
    assert outcome(info) == (True, 4, 8, INCOMPLETE)


def test_slash_without_spaces_inside_brackets_means_of() -> None:
    info = from_title("Show [1-8/12] WEB-DL", 8)
    assert (info.have, info.total, info.status) == (8, 12, INCOMPLETE)


def test_slash_with_spaces_is_a_separator_and_the_total_comes_from_tmdb() -> None:
    info = analyze_series("12 12 12 / 2026 / WEB-DL", TV, eps(3), tmdb_says(8))
    assert (info.have, info.total, info.status) == (3, 8, INCOMPLETE)


def test_slash_with_spaces_and_no_tmdb_answer_leaves_total_unknown() -> None:
    info = analyze_series("12 12 12 / 2026 / WEB-DL", TV, eps(3), tmdb_unknown)
    assert (info.have, info.total, info.status) == (3, None, UNKNOWN)


def test_range_of_total_wins_over_a_fraction_in_the_name() -> None:
    info = from_title("Рамма 1/2 (S3E1-6 of 12)", 6)
    assert outcome(info) == (True, 6, 12, INCOMPLETE)


def lookups(
    title: str, search_name: str = ""
) -> tuple[SeriesInfo, list[tuple[str, int]]]:
    calls: list[tuple[str, int]] = []

    def record(name: str, season: int) -> int | None:
        calls.append((name, season))
        return 8

    info = analyze_series(title, TV, eps(5), record, search_name=search_name)
    return info, calls


def test_title_without_work_name_is_looked_up_by_the_search_name() -> None:
    info, calls = lookups(KINOZAL, "12 12 12")
    assert calls == [("12 12 12", 1)]
    assert (info.have, info.total, info.status) == (5, 8, INCOMPLETE)


def test_work_name_in_the_title_wins_over_the_search_name() -> None:
    _, calls = lookups("Show Name S02 (2024) WEB-DL", "Інша назва")
    assert calls == [("Show Name", 2)]


def test_season_marker_first_in_the_title_uses_the_search_name() -> None:
    _, calls = lookups("S02 (2024) WEB-DL 1080p", "Show Name")
    assert calls == [("Show Name", 2)]


def test_movie_with_one_video_file_is_not_series() -> None:
    info = analyze_series(
        "Film (2020) BDRip 1080p", MOVIE, ["Film.2020.mkv"], tmdb_must_not_be_called
    )
    assert (info.is_series, info.status) == (False, NOT_SERIES)


def test_no_total_in_title_tmdb_10_files_6_is_incomplete() -> None:
    info = analyze_series("Show (2024) WEB-DL 1080p", TV, eps(6), tmdb_says(10))
    assert outcome(info) == (True, 6, 10, INCOMPLETE)


def test_no_total_in_title_tmdb_10_files_10_is_complete() -> None:
    info = analyze_series("Show S01 WEB-DL 1080p", TV, eps(10), tmdb_says(10))
    assert (info.have, info.total, info.status) == (10, 10, COMPLETE)


def test_tmdb_gets_clean_title_and_season_from_name() -> None:
    _, calls = lookups("Show Name S02 (2024) WEB-DL")
    assert calls == [("Show Name", 2)]


def test_only_video_files_are_counted() -> None:
    files = [*eps(6), "Show.S01.nfo", "poster.jpg", "Subs/Show.S01E01.srt"]
    info = analyze_series("Show WEB-DL", TV, files, tmdb_says(10))
    assert info.have == 6


def test_sample_and_trailer_files_are_not_counted() -> None:
    files = [*eps(4), "Sample/sample.mkv", "Show.Trailer.mp4"]
    info = analyze_series("Show WEB-DL", TV, files, tmdb_says(10))
    assert info.have == 4


def test_tmdb_returns_nothing_and_no_total_is_unknown_not_incomplete() -> None:
    info = analyze_series("Show (2024) WEB-DL", TV, eps(6), tmdb_unknown)
    assert outcome(info) == (True, 6, None, UNKNOWN)


def test_no_tmdb_lookup_given_is_unknown() -> None:
    info = analyze_series("Show (2024) WEB-DL", TV, eps(6))
    assert outcome(info) == (True, 6, None, UNKNOWN)


def test_movie_category_means_not_series_even_with_episode_like_files() -> None:
    info = analyze_series("Film", MOVIE, eps(3), tmdb_must_not_be_called)
    assert info.status == NOT_SERIES


def test_no_category_two_sxxexx_files_make_it_a_series() -> None:
    info = analyze_series("Show WEB-DL", None, eps(2), tmdb_says(2))
    assert outcome(info) == (True, 2, 2, COMPLETE)


def test_no_category_one_sxxexx_file_is_not_a_series() -> None:
    info = analyze_series("Show WEB-DL", None, eps(1), tmdb_must_not_be_called)
    assert info.status == NOT_SERIES
