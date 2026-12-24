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
WANTED = ("uk", "ru", "en")


def release(
    languages: str, kind: tuple[bool, bool] = STREAM, quality: int = 1
) -> Candidate:
    return Candidate(tuple(languages.split()), *kind, quality=(quality,))


def test_stream_is_the_best_streamable_release_of_the_language() -> None:
    rows = [release("ukr", DOWNLOAD, quality=2), release("ukr"), release("ukr")]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=1, download=0)]


def test_download_is_hidden_when_the_stream_is_the_best_release() -> None:
    rows = [release("ukr"), release("ukr", DOWNLOAD)]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=0, download=None)]


def test_download_of_the_same_quality_as_the_stream_is_hidden() -> None:
    rows = [release("ukr", DOWNLOAD, quality=2), release("ukr", quality=2)]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=1, download=None)]


def test_download_is_the_best_fitting_release_above_the_stream() -> None:
    rows = [
        release("ukr", NEITHER, quality=3),
        release("ukr", DOWNLOAD, quality=2),
        release("ukr", quality=1),
    ]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=2, download=1)]


def test_download_stays_without_a_stream() -> None:
    assert language_groups([release("eng", DOWNLOAD)], WANTED) == [
        Group("eng", None, 0)
    ]


def test_language_without_a_suitable_release_is_not_shown() -> None:
    rows = [release("ukr", NEITHER), release("eng")]
    assert language_groups(rows, WANTED) == [Group("eng", stream=1, download=None)]


def test_release_with_several_languages_is_in_several_groups() -> None:
    rows = [release("ukr eng")]
    assert language_groups(rows, WANTED) == [
        Group("ukr", stream=0, download=None),
        Group("eng", stream=0, download=None),
    ]


def test_release_without_languages_is_in_no_group() -> None:
    assert language_groups([release("")], WANTED) == []


def test_groups_follow_the_order_of_the_list() -> None:
    rows = [release("ukr"), release("rus"), release("eng")]
    assert [g.language for g in language_groups(rows, ("uk", "ru"))] == ["ukr", "rus"]
    assert [g.language for g in language_groups(rows, ("ru", "uk"))] == ["rus", "ukr"]
    assert [g.language for g in language_groups(rows, ("en", "ru", "uk"))] == [
        "eng",
        "rus",
        "ukr",
    ]


def test_language_outside_the_list_has_no_group() -> None:
    rows = [release("jpn"), release("eng"), release("ukr")]
    assert language_groups(rows, ("uk", "ru")) == [
        Group("ukr", stream=2, download=None)
    ]


def test_release_only_in_languages_outside_the_list_is_in_no_group() -> None:
    assert language_groups([release("eng jpn")], ("uk", "ru")) == []


def test_release_with_a_listed_and_another_language_is_only_in_the_listed_group() -> (
    None
):
    assert language_groups([release("eng ukr")], ("uk", "ru")) == [
        Group("ukr", stream=0, download=None)
    ]


def test_list_code_matches_a_three_letter_track_code() -> None:
    rows = [release("fre"), release("deu")]
    assert [g.language for g in language_groups(rows, ("de", "fr"))] == ["deu", "fra"]


def test_two_letter_and_three_letter_codes_are_one_language() -> None:
    rows = [release("uk"), release("ukr")]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=0, download=None)]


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


def too_big(languages: str, quality: tuple[int, ...]) -> Candidate:
    return Candidate(
        tuple(languages.split()),
        streamable=False,
        downloadable=False,
        quality=quality,
        oversized=True,
    )


def test_oversized_release_above_the_stream_is_a_line_without_a_pick() -> None:
    rows = [too_big("ukr", (3, 3, 1)), release("ukr", quality=1)]
    assert language_groups(rows, WANTED) == [
        Group("ukr", stream=1, download=None, oversized=0)
    ]


def test_language_with_only_oversized_releases_still_has_a_group() -> None:
    assert language_groups([too_big("eng", (3, 3, 1))], WANTED) == [
        Group("eng", stream=None, download=None, oversized=0)
    ]


def test_several_oversized_releases_give_the_best_one() -> None:
    rows = [too_big("ukr", (3, 3, 1)), too_big("ukr", (2, 3, 1))]
    assert language_groups(rows, WANTED) == [
        Group("ukr", stream=None, download=None, oversized=0)
    ]


def test_oversized_release_of_another_language_is_not_a_line_here() -> None:
    rows = [too_big("eng", (3, 3, 1)), release("ukr", quality=1)]
    assert language_groups(rows, WANTED) == [
        Group("ukr", stream=1, download=None),
        Group("eng", stream=None, download=None, oversized=0),
    ]


def test_oversized_release_of_the_same_screen_quality_is_no_line() -> None:
    rows = [
        too_big("ukr", (1, 2, 2)),
        Candidate(("ukr",), True, True, quality=(1, 2, 1)),
    ]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=1, download=None)]


def test_oversized_release_below_the_download_is_no_line() -> None:
    rows = [
        release("ukr", DOWNLOAD, quality=3),
        too_big("ukr", (2, 3, 1)),
        release("ukr", quality=1),
    ]
    assert language_groups(rows, WANTED) == [Group("ukr", stream=2, download=0)]
