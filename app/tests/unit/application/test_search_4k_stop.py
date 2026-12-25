"""Зупинка пошуку: мова закрита, коли кращої 4K вже не буде."""

from application.search import replies
from tests.support.search_rows import (
    NO_DATA,
    STREAMS,
    TOO_FEW,
    TOO_SLOW,
    checked,
    pending,
    record,
)

UK_EN = ("uk", "en")


def test_1080p_stream_and_unchecked_4k_keep_searching() -> None:
    rows = (checked(res="1080p", hdr="Dolby Vision"), pending(advice=TOO_SLOW))
    assert not replies.is_settled(record(*rows))
    assert replies.unneeded_rows(record(*rows)) == set()


def test_1080p_dolby_vision_is_not_better_than_checked_4k_stream() -> None:
    rows = (
        checked(res="2160p", hdr="HDR10"),
        pending(res="1080p", hdr="Dolby Vision", title="Dune 1080p Ukr"),
    )
    assert replies.is_settled(record(*rows))
    assert replies.unneeded_rows(record(*rows)) == {1}


def test_4k_stream_and_unchecked_4k_with_better_hdr_that_should_stream_keep_searching() -> (
    None
):
    rows = (
        checked(res="2160p", hdr="HDR10"),
        pending(hdr="Dolby Vision", advice=STREAMS),
    )
    assert replies.unneeded_rows(record(*rows)) == set()


def test_4k_stream_and_unchecked_4k_with_better_hdr_and_no_estimate_keep_searching() -> (
    None
):
    rows = (
        checked(res="2160p", hdr="HDR10"),
        pending(hdr="Dolby Vision", advice=NO_DATA),
    )
    assert replies.unneeded_rows(record(*rows)) == set()


def test_4k_stream_is_final_when_better_hdr_is_estimated_not_to_stream() -> None:
    rows = (
        checked(res="2160p", hdr="HDR10"),
        pending(hdr="Dolby Vision", advice=TOO_SLOW),
    )
    assert replies.is_settled(record(*rows))
    assert replies.unneeded_rows(record(*rows)) == {1}


def test_4k_stream_is_final_when_better_hdr_has_too_few_seeders() -> None:
    rows = (
        checked(res="2160p", hdr="HDR10"),
        pending(hdr="Dolby Vision", advice=TOO_FEW),
    )
    assert replies.is_settled(record(*rows))


def test_better_source_of_the_same_hdr_does_not_keep_searching_4k() -> None:
    rows = (
        checked(res="2160p", hdr="HDR10", source="web-dl"),
        pending(hdr="HDR10", source="remux"),
    )
    assert replies.is_settled(record(*rows))


def test_4k_dolby_vision_stream_closes_the_language() -> None:
    rows = (checked(res="2160p", hdr="Dolby Vision"), pending(hdr="SDR"))
    assert replies.is_settled(record(*rows))


def test_closed_language_skips_releases_naming_only_it() -> None:
    rows = (
        checked(res="2160p", hdr="Dolby Vision", langs="ukr"),
        pending(title="Dune 2021 2160p Ukr"),
        pending(title="Dune 2021 2160p Eng"),
        pending(title="Dune 2021 2160p Ukr Eng"),
        pending(title="Dune 2021 2160p"),
    )
    found = record(*rows, languages=UK_EN)
    assert not replies.is_settled(found)
    assert replies.unneeded_rows(found) == {1}


def test_language_without_stream_and_without_releases_to_check_is_closed() -> None:
    rows = (
        checked(res="2160p", hdr="Dolby Vision", langs="ukr"),
        checked(res="1080p", langs="eng", advice=TOO_SLOW),
        pending(title="Dune 2021 2160p Ukr"),
    )
    found = record(*rows, languages=UK_EN)
    assert replies.is_settled(found)
    assert replies.unneeded_rows(found) == {2}


def test_all_languages_closed_drops_every_unchecked_release() -> None:
    rows = (
        checked(res="2160p", hdr="Dolby Vision", langs="ukr eng"),
        pending(title="Dune 2021 2160p"),
        pending(title="Dune 2021 1080p Eng", res="1080p"),
    )
    found = record(*rows, languages=UK_EN)
    assert replies.is_settled(found)
    assert replies.unneeded_rows(found) == {1, 2}


def test_one_open_language_keeps_unnamed_releases() -> None:
    rows = (
        checked(res="2160p", hdr="Dolby Vision", langs="ukr"),
        pending(title="Dune 2021 2160p"),
    )
    found = record(*rows, languages=UK_EN)
    assert replies.unneeded_rows(found) == set()


def test_screener_stream_does_not_close_the_language() -> None:
    cam = checked(res="2160p", hdr="Dolby Vision", source="cam")
    found = record(cam, pending(hdr="SDR"))
    assert not replies.is_settled(found)
