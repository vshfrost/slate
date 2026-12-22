"""Вибір ▶️ і ⬇️ для мови та назви груп (чисті функції)."""

import pytest

from application.search.language_picks import (
    Candidate,
    Group,
    canonical,
    heading,
    language_groups,
)

STREAM = (True, True)  # придатна й для стріму, і для скачування
DOWNLOAD = (False, True)
NEITHER = (False, False)


def release(
    languages: str, kind: tuple[bool, bool] = STREAM, quality: int = 1
) -> Candidate:
    return Candidate(tuple(languages.split()), *kind, quality=(quality,))


def test_stream_is_the_best_streamable_release_of_the_language() -> None:
    rows = [release("ukr", DOWNLOAD, quality=2), release("ukr"), release("ukr")]
    assert language_groups(rows) == [Group("ukr", stream=1, download=0)]


def test_download_is_hidden_when_the_stream_is_the_best_release() -> None:
    rows = [release("ukr"), release("ukr", DOWNLOAD)]
    assert language_groups(rows) == [Group("ukr", stream=0, download=None)]


def test_download_of_the_same_quality_as_the_stream_is_hidden() -> None:
    rows = [release("ukr", DOWNLOAD, quality=2), release("ukr", quality=2)]
    assert language_groups(rows) == [Group("ukr", stream=1, download=None)]


def test_download_is_the_best_fitting_release_above_the_stream() -> None:
    rows = [
        release("ukr", NEITHER, quality=3),
        release("ukr", DOWNLOAD, quality=2),
        release("ukr", quality=1),
    ]
    assert language_groups(rows) == [Group("ukr", stream=2, download=1)]


def test_download_stays_without_a_stream() -> None:
    assert language_groups([release("eng", DOWNLOAD)]) == [Group("eng", None, 0)]


def test_language_without_a_suitable_release_is_not_shown() -> None:
    rows = [release("ukr", NEITHER), release("eng")]
    assert language_groups(rows) == [Group("eng", stream=1, download=None)]


def test_release_with_several_languages_is_in_several_groups() -> None:
    rows = [release("ukr eng")]
    assert language_groups(rows) == [
        Group("ukr", stream=0, download=None),
        Group("eng", stream=0, download=None),
    ]


def test_release_without_languages_is_in_no_group() -> None:
    assert language_groups([release("")]) == []


def test_ukrainian_russian_spanish_english_go_first_then_by_appearance() -> None:
    rows = [release(code) for code in ("jpn", "eng", "fra", "spa", "rus", "ukr")]
    shown = [group.language for group in language_groups(rows)]
    assert shown == ["ukr", "rus", "spa", "eng", "jpn", "fra"]


def test_two_letter_and_three_letter_codes_are_one_language() -> None:
    rows = [release("uk"), release("ukr")]
    assert language_groups(rows) == [Group("ukr", stream=0, download=None)]


@pytest.mark.parametrize(
    ("code", "language"),
    [
        ("ukr", "ukr"),
        ("UK", "ukr"),
        ("fre", "fra"),
        ("ger", "deu"),
        ("eng", "eng"),
        ("xyz", "xyz"),
        ("und", None),
        ("", None),
    ],
)
def test_track_code_becomes_a_language(code: str, language: str | None) -> None:
    assert canonical(code) == language


@pytest.mark.parametrize(
    ("language", "title"),
    [
        ("ukr", "Українською"),
        ("rus", "Російською"),
        ("spa", "Іспанською"),
        ("eng", "Англійською"),
        ("jpn", "Японською"),
        ("xyz", "Мовою «xyz»"),
    ],
)
def test_group_is_named_by_language(language: str, title: str) -> None:
    assert heading(language) == title
