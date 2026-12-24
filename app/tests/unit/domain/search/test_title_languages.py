"""Мова озвучення з назви роздачі: чи варто перевіряти файл (чиста функція)."""

import pytest

from domain.search.title_languages import named_languages, worth_checking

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
