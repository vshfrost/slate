"""Звірка назв файлів роздачі з вибраним твором."""

import pytest

from domain.search.file_names import Chosen, FilesVerdict, check_files
from domain.search.relevance import Work

YEAR = 2026
DUNE = Work(kind="movie", names=("Дюна", "Dune"), year=2021)
SHOW = Work(kind="tv", names=("Андор", "Andor"), year=2022, seasons=frozenset({1, 2}))


def check(
    *paths: str,
    work: Work | None = DUNE,
    query: str = "Дюна",
    release: str = "Дюна 2021 1080p WEB-DL Ukr",
    doubt: bool = False,
) -> FilesVerdict:
    chosen = Chosen(query=query, release=release, work=work, doubt=doubt)
    return check_files(paths, chosen, current_year=YEAR)


def andor(*paths: str, release: str = "Andor S01 2022 1080p WEB-DL") -> FilesVerdict:
    return check(*paths, work=SHOW, query="Андор", release=release)


@pytest.mark.parametrize(
    "path",
    [
        "Dune/Dune.2021.2160p.WEB-DL.mkv",
        "Дюна (2021).mkv",
        "[group] Dune 2021 1080p.mkv",
        "www.example.org - Dune (2021).mkv",
        "Dune.2020.1080p.mkv",
        "Dune.2021.1080p/movie.mkv",
    ],
)
def test_file_named_as_the_film_matches(path: str) -> None:
    assert check(path).outcome == "match"


@pytest.mark.parametrize(
    "path",
    [
        "movie.mkv",
        "01.mkv",
        "Film/film.mkv",
        "BDMV/STREAM/00000.m2ts",
        "VTS_01_1.vob",
        "sample.mkv",
        "video_1080p.mkv",
    ],
)
def test_file_name_without_a_title_says_nothing(path: str) -> None:
    assert check(path).outcome == "silent"


def test_episode_names_without_a_show_title_say_nothing() -> None:
    verdict = andor(
        "Andor/S01E01.mkv",
        "Andor/S01E02 - The Eye.mkv",
        "Season 1/03. Reckoning 1080p.mkv",
        "Серія 4.mkv",
    )

    assert verdict.outcome == "silent"


def test_series_files_under_a_film_are_another_title() -> None:
    verdict = check("Black Clover S02E12.mkv")

    assert verdict == FilesVerdict("other_title", ("Black Clover S02E12.mkv",))


def test_another_series_is_another_title() -> None:
    verdict = andor("x/Black.Clover.S01E01.mkv", "x/Black.Clover.S01E02.mkv")

    assert verdict == FilesVerdict(
        "other_title", ("Black.Clover.S01E01.mkv", "Black.Clover.S01E02.mkv")
    )


@pytest.mark.parametrize(
    "path",
    [
        "Black.Clover.2017.1080p.mkv",
        "Dune.1984.1080p.mkv",
        "Dune 2 2021.mkv",
        "Dune2.2024.mkv",
        "Matrix/The.Matrix.1999.BDRip.mkv",
    ],
)
def test_file_of_another_film_is_another_title(path: str) -> None:
    assert check(path).outcome == "other_title"


def test_one_fitting_file_is_enough() -> None:
    verdict = check("Pack/Dune.1984.1080p.mkv", "Pack/Dune.2021.1080p.mkv")

    assert verdict.outcome == "match"


@pytest.mark.parametrize(
    "path",
    [
        "Andor.S02E01.mkv",
        "Andor/Season 2/05.mkv",
        "Андор 2 сезон/Andor 2x03.mkv",
    ],
)
def test_files_of_another_season_than_the_release_names(path: str) -> None:
    assert andor(path).outcome == "other_season"


def test_season_of_the_query_outweighs_the_release_title() -> None:
    verdict = check(
        "Andor.S01E01.mkv",
        work=SHOW,
        query="Андор 2 сезон",
        release="Andor 2022 1080p WEB-DL",
    )

    assert verdict.outcome == "other_season"


def test_season_missing_from_catalog_is_another_season() -> None:
    verdict = andor("Andor.S05E01.mkv", release="Andor 2022 1080p WEB-DL")

    assert verdict.outcome == "other_season"


def test_pack_with_the_wanted_season_matches() -> None:
    verdict = andor("Andor.S01E01.mkv", "Andor.S02E01.mkv", "Andor.S00E01.mkv")

    assert verdict.outcome == "match"


@pytest.mark.parametrize(
    ("work", "path"),
    [
        (Work(kind="movie", names=("The Matrix",), year=1999), "Matrix.1999.mkv"),
        (Work(kind="movie", names=("Брат",), year=1997), "Brat.1997.DVDRip.mkv"),
        (
            Work(kind="movie", names=("The Lord of the Rings: The Two Towers",)),
            "The.Two.Towers.2002.mkv",
        ),
    ],
)
def test_usual_spellings_of_the_name_match(work: Work, path: str) -> None:
    assert check(path, work=work, query=work.names[0]).outcome == "match"


@pytest.mark.parametrize(
    ("work", "path"),
    [
        (Work(kind="tv", names=("The Last of Us",)), "TLOU.S01E01.mkv"),
        (Work(kind="movie", names=("Dune: Part Two",), year=2024), "Dune2.2024.mkv"),
    ],
)
def test_short_and_glued_names_match(work: Work, path: str) -> None:
    assert check(path, work=work, query=work.names[0]).outcome == "match"


@pytest.mark.parametrize(
    ("name", "path"),
    [
        ("Rec2", "Rec2.2021.mkv"),
        ("Room9", "Room.9.2021.mkv"),
        ("Room9", "Room9.2021.mkv"),
    ],
)
def test_film_with_a_digit_glued_to_its_name_matches(name: str, path: str) -> None:
    work = Work(kind="movie", names=(name,), year=2021)

    verdict = check(path, work=work, query=name, release=f"{name} 2021 1080p")

    assert verdict.outcome == "match"


def test_glued_digit_in_the_query_matches_when_the_catalog_has_another_name() -> None:
    work = Work(kind="movie", names=("Репортаж 2",), year=2021)

    verdict = check("Rec2.2021.mkv", work=work, query="Rec2", release="Rec2 2021 1080p")

    assert verdict.outcome == "match"


def test_without_catalog_the_release_names_count() -> None:
    verdict = check(
        "Dune.2021.mkv", work=None, release="Дюна / Dune (2021) 1080p WEB-DL"
    )

    assert verdict.outcome == "match"


def test_without_catalog_another_title_is_still_refused() -> None:
    verdict = check(
        "Black Clover S02E12.mkv", work=None, release="Дюна / Dune (2021) 1080p"
    )

    assert verdict.outcome == "other_title"


def test_without_catalog_a_name_in_another_alphabet_says_nothing() -> None:
    assert check("Dune.2021.mkv", work=None).outcome == "silent"


def test_doubtful_release_is_checked_against_its_own_names_too() -> None:
    verdict = check(
        "Arrakis.2021.mkv",
        release="Arrakis (2021) 1080p",
        doubt=True,
    )

    assert verdict.outcome == "match"
