"""Яка версія краща: нова замінює активну лише тоді, коли строго краща за порядком якості листа."""

from dataclasses import replace

from domain.waitlist.choice import Release
from domain.waitlist.conditions import Conditions
from domain.waitlist.upgrade import OnScreen, upgrades

ALL = Conditions(
    resolutions=("720p", "1080p", "4K"),
    ranges=("SDR", "HDR", "Dolby Vision"),
    sources=("cam", "web-dl", "bluray", "remux"),
    languages=("uk", "ru"),
    auto_add=True,
)


def _release(**changes: object) -> Release:
    base = {
        "resolution": "1080p",
        "range": "SDR",
        "source": "web-dl",
        "languages": ("uk",),
    }
    return Release(**{**base, **changes})  # type: ignore[arg-type]


def _screen(
    *, known: bool = True, episodes: int | None = None, **changes: object
) -> OnScreen:
    return OnScreen(_release(**changes), languages_known=known, episodes=episodes)


def _conditions(**changes: object) -> Conditions:
    return replace(ALL, **changes)  # type: ignore[arg-type]


def test_higher_resolution_replaces() -> None:
    assert upgrades(ALL, _screen(resolution="1080p"), _screen(resolution="4K"))


def test_same_version_does_not_replace() -> None:
    assert not upgrades(ALL, _screen(), _screen())


def test_worse_version_does_not_replace() -> None:
    assert not upgrades(ALL, _screen(resolution="4K"), _screen(resolution="1080p"))


def test_worse_version_does_not_replace_when_shown_one_does_not_fit_conditions() -> (
    None
):
    only_web = _conditions(sources=("web-dl",))
    remux_4k = _screen(resolution="4K", source="remux")
    assert not upgrades(only_web, remux_4k, _screen(resolution="1080p"))


def test_conditions_for_1080p_only_keep_4k_in_chosen_language() -> None:
    only_1080 = _conditions(resolutions=("1080p",))
    assert not upgrades(only_1080, _screen(resolution="4K"), _screen())


def test_new_version_outside_conditions_never_replaces() -> None:
    only_1080 = _conditions(resolutions=("1080p",))
    assert not upgrades(only_1080, _screen(resolution="720p"), _screen(resolution="4K"))


def test_shown_version_without_chosen_language_yields_to_lower_quality_with_one() -> (
    None
):
    english_4k = _screen(resolution="4K", languages=("en",))
    assert upgrades(ALL, english_4k, _screen(resolution="720p"))


def test_unknown_languages_of_shown_version_do_not_count_as_missing() -> None:
    unread = _screen(resolution="4K", known=False, languages=())
    assert not upgrades(ALL, unread, _screen(resolution="1080p"))


def test_earlier_language_wins_only_at_equal_quality() -> None:
    russian = _screen(languages=("ru",))
    assert upgrades(ALL, russian, _screen(languages=("uk",)))
    assert not upgrades(
        ALL, _screen(resolution="4K", languages=("ru",)), _screen(languages=("uk",))
    )


def test_any_regular_version_replaces_screener() -> None:
    screener = _screen(resolution="4K", source="cam")
    assert upgrades(ALL, screener, _screen(resolution="720p"))


def test_screener_does_not_replace_regular_version() -> None:
    assert not upgrades(
        ALL, _screen(resolution="720p"), _screen(resolution="4K", source="cam")
    )


def test_season_with_fewer_episodes_does_not_replace() -> None:
    assert not upgrades(
        ALL,
        _screen(episodes=8),
        _screen(resolution="4K", episodes=5),
    )


def test_season_with_same_or_more_episodes_replaces() -> None:
    assert upgrades(ALL, _screen(episodes=8), _screen(resolution="4K", episodes=8))
    assert upgrades(ALL, _screen(episodes=5), _screen(resolution="4K", episodes=8))


def test_unknown_episode_count_does_not_stop_replacement() -> None:
    assert upgrades(ALL, _screen(episodes=8), _screen(resolution="4K"))
