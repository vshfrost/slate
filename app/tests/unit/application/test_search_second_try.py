"""Друга спроба для 4K, що не прочиталась: кого повторюємо."""

from dataclasses import replace

from application.search.second_try import MAX_PER_LANGUAGE, second_try
from tests.support.search_rows import (
    TOO_SLOW,
    checked,
    pending,
    record,
    unread,
)

UK_EN = ("uk", "en")


def test_language_without_4k_stream_retries_unread_4k_with_that_language() -> None:
    rows = (checked(res="1080p"), unread())
    assert second_try(record(*rows)) == [(1, ("uk",))]


def test_language_with_4k_stream_is_not_retried() -> None:
    rows = (checked(res="2160p"), unread())
    assert second_try(record(*rows)) == []


def test_only_the_language_without_4k_stream_gets_retries() -> None:
    rows = (
        checked(res="2160p", langs="ukr"),
        unread(title="Dune 2021 2160p WEB-DL Ukr"),
        unread(title="Dune 2021 2160p WEB-DL Eng"),
    )
    assert second_try(record(*rows, languages=UK_EN)) == [(2, ("en",))]


def test_1080p_and_720p_are_not_retried() -> None:
    rows = (unread(res="1080p"), unread(res="720p"))
    assert second_try(record(*rows)) == []


def test_two_seeders_are_not_enough() -> None:
    assert second_try(record(unread(seeders=2))) == []


def test_three_seeders_are_enough() -> None:
    assert second_try(record(unread(seeders=3))) == [(0, ("uk",))]


def test_row_skipped_without_reading_is_not_retried() -> None:
    skipped = replace(unread(), unread=False)
    assert second_try(record(skipped)) == []


def test_nothing_to_retry_while_some_row_is_still_unchecked() -> None:
    rows = (unread(), pending())
    assert second_try(record(*rows)) == []


def test_rows_already_chosen_are_not_chosen_again() -> None:
    rows = (replace(unread(), retry_for="uk", retried=True), unread(link="w"))
    assert second_try(record(*rows)) == []


def test_at_most_four_retries_per_language() -> None:
    rows = tuple(unread(link=str(n)) for n in range(MAX_PER_LANGUAGE + 2))
    chosen = second_try(record(*rows))
    assert [index for index, _ in chosen] == [0, 1, 2, 3]


def test_retries_that_should_stream_come_first() -> None:
    slow = [unread(advice=TOO_SLOW, link=str(n)) for n in range(4)]
    fast = unread(link="fast")
    chosen = second_try(record(*slow, fast))
    assert [index for index, _ in chosen] == [4, 0, 1, 2]


def test_title_without_language_is_retried_after_titles_naming_it() -> None:
    nameless = [unread(title="Dune 2021 2160p WEB-DL", link=str(n)) for n in range(2)]
    named = [unread(link=str(n)) for n in range(3)]
    chosen = second_try(record(*nameless, *named))
    assert [index for index, _ in chosen] == [2, 3, 4, 0]


def test_title_without_language_is_retried_when_no_title_names_it() -> None:
    rows = (unread(title="Dune 2021 2160p WEB-DL"),)
    assert second_try(record(*rows)) == [(0, ("uk",))]


def test_title_naming_another_language_is_not_retried_for_this_one() -> None:
    rows = (unread(title="Dune 2021 2160p WEB-DL Eng"),)
    assert second_try(record(*rows, languages=("uk", "en"))) == [(0, ("en",))]


def test_nameless_title_counts_towards_the_cap_of_each_language() -> None:
    nameless = unread(title="Dune 2021 2160p WEB-DL")
    named = [unread(link=str(n)) for n in range(4)]
    chosen = second_try(record(nameless, *named, languages=UK_EN))
    assert dict(chosen)[0] == ("en",)
    assert len([i for i, langs in chosen if "uk" in langs]) == MAX_PER_LANGUAGE
