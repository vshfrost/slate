"""Вибір роздачі листа за умовами запису: що підходить і яка з підхожих краща."""

import pytest

from domain.waitlist.choice import Release, best, fits, preference
from domain.waitlist.conditions import Conditions

ALL = Conditions(
    resolutions=("720p", "1080p", "4K"),
    ranges=("SDR", "HDR", "Dolby Vision"),
    sources=("cam", "web-dl", "bluray", "remux"),
    languages=("uk", "ru"),
    auto_add=True,
)


def _conditions(**changes: object) -> Conditions:
    base = {
        "resolutions": ("1080p", "4K"),
        "ranges": ("SDR", "HDR"),
        "sources": ("web-dl", "remux"),
        "languages": ("uk",),
        "auto_add": True,
    }
    return Conditions(**{**base, **changes})  # type: ignore[arg-type]


def _release(**changes: object) -> Release:
    base = {
        "resolution": "4K",
        "range": "HDR",
        "source": "web-dl",
        "languages": ("uk",),
    }
    return Release(**{**base, **changes})  # type: ignore[arg-type]


def test_release_matching_every_category_fits() -> None:
    assert fits(_conditions(), _release())


@pytest.mark.parametrize(
    "release",
    [
        _release(resolution="720p"),
        _release(range="Dolby Vision"),
        _release(source="bluray"),
        _release(languages=("ru",)),
    ],
    ids=["resolution", "range", "source", "language"],
)
def test_release_missing_one_category_does_not_fit(release: Release) -> None:
    assert not fits(_conditions(), release)


def test_one_match_inside_a_category_is_enough() -> None:
    conditions = _conditions(languages=("uk", "ru"))
    assert fits(conditions, _release(languages=("ru",)))
    assert fits(conditions, _release(languages=("en", "ru")))


def test_release_without_known_language_does_not_fit() -> None:
    assert not fits(_conditions(), _release(languages=()))


def test_regular_release_beats_screener_of_higher_resolution() -> None:
    conditions = _conditions(sources=("cam", "web-dl"))
    releases = [
        _release(resolution="4K", source="cam"),
        _release(resolution="1080p", source="web-dl"),
    ]
    assert best(conditions, releases) == 1


def test_higher_resolution_beats_better_range() -> None:
    releases = [
        _release(resolution="1080p", range="Dolby Vision"),
        _release(resolution="4K", range="SDR"),
    ]
    assert best(ALL, releases) == 1


def test_4k_sdr_beats_1080p_dolby_vision() -> None:
    releases = [
        _release(resolution="1080p", range="Dolby Vision"),
        _release(resolution="4K", range="SDR"),
    ]
    assert best(_conditions(ranges=("SDR", "Dolby Vision")), releases) == 1


def test_range_decides_when_resolution_is_equal() -> None:
    releases = [_release(range="SDR"), _release(range="HDR"), _release(range="SDR")]
    assert best(_conditions(), releases) == 1


def test_dolby_vision_beats_hdr_when_resolution_is_equal() -> None:
    releases = [_release(range="HDR"), _release(range="Dolby Vision")]
    assert best(ALL, releases) == 1


def test_source_decides_when_resolution_and_range_are_equal() -> None:
    releases = [_release(source="web-dl"), _release(source="remux")]
    assert best(_conditions(), releases) == 1


def test_4k_in_second_language_beats_1080p_in_first_language() -> None:
    conditions = _conditions(languages=("uk", "ru"))
    releases = [
        _release(resolution="1080p", languages=("uk",)),
        _release(resolution="4K", languages=("ru",)),
    ]
    assert best(conditions, releases) == 1


def test_first_language_wins_when_quality_is_equal() -> None:
    conditions = _conditions(languages=("uk", "ru"))
    releases = [_release(languages=("ru",)), _release(languages=("uk",))]
    assert best(conditions, releases) == 1


def test_language_order_is_the_order_of_the_conditions() -> None:
    conditions = _conditions(languages=("ru", "uk"))
    releases = [_release(languages=("uk",)), _release(languages=("ru",))]
    assert best(conditions, releases) == 1


def test_best_ignores_releases_that_do_not_fit() -> None:
    releases = [_release(resolution="4K", range="Dolby Vision"), _release(range="SDR")]
    assert best(_conditions(), releases) == 1


def test_nothing_fits_means_no_best() -> None:
    assert best(_conditions(), [_release(resolution="720p")]) is None
    assert best(_conditions(), []) is None


def test_preference_puts_screener_below_every_regular_release() -> None:
    conditions = _conditions(sources=("cam", "web-dl"))
    screener = preference(conditions, _release(resolution="4K", source="cam"))
    regular = preference(conditions, _release(resolution="720p", source="web-dl"))
    assert screener < regular
