"""Мова озвучення з назви роздачі: чи варто перевіряти файл (чиста функція)."""

import pytest

from domain.search.title_languages import (
    listed_languages,
    named_languages,
    track_title_languages,
    worth_checking,
)

WANTED = ("uk", "ru")


@pytest.mark.parametrize(
    "title",
    [
        "Dune 2021 1080p WEB-DL FRENCH",
        "Dune 2021 1080p WEB-DL German English",
        "Дюна 2021 1080p WEB-DL Eng",
        "Dune 2021 FRENCH Sub Ukr",
    ],
)
def test_title_naming_only_languages_outside_the_list_is_not_checked(
    title: str,
) -> None:
    assert not worth_checking(title, WANTED)


@pytest.mark.parametrize(
    "title",
    [
        "Дюна 2021 1080p WEB-DL Ukr",
        "Dune 2021 1080p WEB-DL Rus Eng",
        "Dune 2021 1080p WEB-DL Ukrainian",
        "Дюна 2021 1080p WEB-DL Укр",
    ],
)
def test_title_naming_a_listed_language_is_checked(title: str) -> None:
    assert worth_checking(title, WANTED)


@pytest.mark.parametrize(
    "title",
    [
        "Dune 2021 1080p WEB-DL",
        "Dune 2021 1080p WEB-DL MULTi.FRENCH",
        "Dune 2021 1080p WEB-DL Dual FRENCH",
    ],
)
def test_title_without_a_language_or_with_a_multi_mark_is_checked(title: str) -> None:
    assert worth_checking(title, WANTED)


def test_list_decides_which_named_language_counts() -> None:
    assert not worth_checking("Dune 2021 1080p Ukr", ("en",))
    assert worth_checking("Dune 2021 1080p Eng", ("en",))


def test_named_languages_come_in_title_order_as_short_codes() -> None:
    found = named_languages("Dune 2021 Rus Ukr Eng")
    assert found.languages == ("ru", "uk", "en")
    assert not found.multi


def test_multi_mark_is_reported() -> None:
    assert named_languages("Dune 2021 MULTi").multi
    assert named_languages("Dune 2021 Dual").multi


@pytest.mark.parametrize(
    "title",
    [
        "Dune: Part One (2021) BDRip 4K 2160p HDR H.265 2xUkr/Eng | Sub Eng",
        "Dune: Part One (2021) UHD BDRemux 4K 2160p HDR Dolby Vision 2xUkr/Eng | Sub Eng",
    ],
)
def test_track_count_before_a_language_does_not_hide_it(title: str) -> None:
    assert named_languages(title).languages == ("uk", "en")
    assert worth_checking(title, WANTED)


def test_track_count_before_any_language_is_recognised() -> None:
    assert named_languages("Dune 2021 2160p 3xRus").languages == ("ru",)
    assert named_languages("Dune 2021 2160p Ukr/2xEng").languages == ("uk", "en")


def test_track_count_with_cyrillic_x_and_cyrillic_names() -> None:
    assert named_languages("Дюна 2021 2160p 2хУкр/Англ").languages == ("uk", "en")


def test_track_count_of_a_language_outside_the_list_is_still_not_checked() -> None:
    assert not worth_checking("Dune 2021 2160p 2xEng", WANTED)


def test_track_count_inside_subtitles_does_not_name_a_voice_language() -> None:
    title = "Dune 2021 2160p Sub 2xUkr/Eng"
    assert named_languages(title).languages == ()
    assert listed_languages(title, WANTED) == ()


def test_languages_without_a_track_count_and_ukraine_stay_as_before() -> None:
    assert named_languages("Dune 2021 2160p Ukr/Eng").languages == ("uk", "en")
    assert named_languages("Dune 2021 2160p Ukraine").languages == ("uk",)


def test_track_title_names_the_language_without_a_year_or_quality() -> None:
    assert track_title_languages("Ukrainian 5.1") == ("uk",)
    assert track_title_languages("Russian / English") == ("ru", "en")


def test_dubbing_in_a_track_title_means_ukrainian() -> None:
    assert track_title_languages("Дубляж") == ("uk",)


def test_track_title_without_a_language_names_nothing() -> None:
    assert track_title_languages("Commentary 2.0") == ()
