"""Злиття пошуків, трейлери, рік із запиту."""

import pytest

from domain.search.releases import (
    FoundRelease,
    merge_releases,
    other_language,
    split_year,
)


def release(title: str, link: str, indexer: str = "Toloka") -> FoundRelease:
    return FoundRelease(title=title, indexer=indexer, link=link)


def test_same_link_is_listed_once_and_the_first_wins() -> None:
    first = release("Дюна 2160p", "magnet:?xt=urn:btih:aa")
    second = release("Dune 2160p", "magnet:?xt=urn:btih:aa", "RuTracker")
    assert merge_releases([first, second]) == ([first], 0)


def test_same_tracker_and_title_is_listed_once() -> None:
    first = release("Dune  2024 2160p", "http://p/1")
    second = release("dune 2024 2160P", "http://p/2")
    assert merge_releases([first, second]) == ([first], 0)


def test_same_title_on_two_trackers_stays_twice() -> None:
    rows = [release("Dune 2160p", "l1"), release("Dune 2160p", "l2", "RuTracker")]
    assert merge_releases(rows) == (rows, 0)


@pytest.mark.parametrize("word", ["Трейлер", "Trailer", "SAMPLE", "sample", "тизер"])
def test_trailers_and_samples_are_counted_not_listed(word: str) -> None:
    film = release("Dune 2024 1080p", "l1")
    extra = release(f"Dune 2024 1080p {word}", "l2")
    assert merge_releases([film, extra, extra]) == ([film], 1)


@pytest.mark.parametrize(
    ("text", "title", "year"),
    [
        ("Дюна 2021", "Дюна", 2021),
        ("Dune (2024)", "Dune", 2024),
        ("Дюна", "Дюна", None),
        ("1917", "1917", None),
        ("Blade Runner 2049", "Blade Runner 2049", None),
    ],
)
def test_year_at_the_end_of_the_query(text: str, title: str, year: int | None) -> None:
    assert split_year(text, current_year=2026) == (title, year)


@pytest.mark.parametrize(("title", "language"), [("Дюна", "en-US"), ("Dune", "uk-UA")])
def test_second_language_is_the_other_one(title: str, language: str) -> None:
    assert other_language(title) == language
