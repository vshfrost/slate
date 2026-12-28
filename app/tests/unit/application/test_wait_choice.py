"""Вибір роздач листа з перевіреної видачі: умови запису, придатність для телевізора, порядок."""

from dataclasses import replace

import pytest

from application.search import replies
from application.waitlist.choice import Pick, ranked, release_of
from domain.releases.file_check import Verdict
from domain.waitlist.choice import Release
from domain.waitlist.conditions import Conditions
from tests.support.search_rows import TOO_FEW, TOO_SLOW, checked, record

CONDITIONS = Conditions(
    resolutions=("720p", "1080p", "4K"),
    ranges=("SDR", "HDR", "Dolby Vision"),
    sources=("web-dl", "bluray", "remux"),
    languages=("uk", "ru"),
    auto_add=False,
)


def test_row_is_described_in_the_terms_of_the_conditions() -> None:
    row = checked(res="2160p", hdr="HDR10+", source="webrip", langs="ukr rus")
    assert release_of(row) == Release("4K", "HDR", "web-dl", ("uk", "ru"))


@pytest.mark.parametrize(
    ("hdr", "range_"),
    [("SDR", "SDR"), ("", "SDR"), ("HDR10", "HDR"), ("Dolby Vision", "Dolby Vision")],
)
def test_screen_hdr_is_one_of_three_ranges(hdr: str, range_: str) -> None:
    assert release_of(checked(hdr=hdr)).range == range_


@pytest.mark.parametrize(
    ("source", "named"),
    [
        ("cam", "cam"),
        ("remux", "remux"),
        ("bdrip", "bluray"),
        ("web-dl", "web-dl"),
        ("webrip", "web-dl"),
        ("hdtv", "web-dl"),
        ("other", "web-dl"),
    ],
)
def test_source_is_one_of_four_sources(source: str, named: str) -> None:
    assert release_of(checked(source=source)).source == named


def test_streamable_row_is_picked_with_the_stream_mark() -> None:
    picks = ranked(record(checked(), languages=("uk", "ru")), CONDITIONS)
    assert picks == [Pick(index=0, stream=True, language="uk")]


def test_row_for_download_only_is_still_a_pick() -> None:
    picks = ranked(record(checked(advice=TOO_SLOW)), CONDITIONS)
    assert picks == [Pick(index=0, stream=False, language="uk")]


def test_row_the_tv_cannot_play_is_not_picked_even_for_download() -> None:
    rows = (checked(res="2160p", advice=TOO_FEW), checked(res="1080p"))
    assert [p.index for p in ranked(record(*rows), CONDITIONS)] == [1]


def test_only_row_the_tv_cannot_play_gives_no_pick() -> None:
    assert ranked(record(checked(advice=TOO_FEW)), CONDITIONS) == []


def test_row_that_asks_for_a_better_release_is_not_picked() -> None:
    worse = replies.short_verdict(Verdict.BETTER_RELEASE)
    row = replace(checked(res="2160p"), check=worse)
    assert ranked(record(row), CONDITIONS) == []


def test_row_that_does_not_fit_the_conditions_is_not_picked() -> None:
    only_4k = Conditions(
        resolutions=("4K",),
        ranges=CONDITIONS.ranges,
        sources=CONDITIONS.sources,
        languages=CONDITIONS.languages,
        auto_add=False,
    )
    assert ranked(record(checked(res="1080p")), only_4k) == []


def test_unchecked_row_is_not_picked() -> None:
    assert ranked(record(replace(checked(), check="")), CONDITIONS) == []


def test_picks_go_best_first() -> None:
    rows = (
        checked(res="1080p", hdr="Dolby Vision"),
        checked(res="2160p", hdr="SDR"),
        checked(res="1080p", hdr="SDR"),
    )
    assert [p.index for p in ranked(record(*rows), CONDITIONS)] == [1, 0, 2]


def test_pick_language_is_the_first_of_the_conditions_the_row_has() -> None:
    row = checked(langs="rus ukr")
    picks = ranked(record(row, languages=("uk", "ru")), CONDITIONS)
    assert picks[0].language == "uk"


def test_language_priority_breaks_a_tie_between_rows() -> None:
    rows = (checked(langs="rus"), checked(langs="ukr"))
    picks = ranked(record(*rows, languages=("uk", "ru")), CONDITIONS)
    assert [p.index for p in picks] == [1, 0]


def test_language_removed_from_settings_is_not_a_pick_language() -> None:
    conditions = replace(CONDITIONS, languages=("uk", "de"))
    rows = (checked(res="1080p", langs="ukr"), checked(res="2160p", langs="deu"))
    picks = ranked(record(*rows, languages=("uk",)), conditions)
    assert [(p.index, p.language) for p in picks] == [(0, "uk")]
