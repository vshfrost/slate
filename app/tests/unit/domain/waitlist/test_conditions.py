"""Умови очікування запису листа: початкові з налаштувань, вибір значень, мови з налаштувань."""

import pytest

from domain.shared.errors import InvalidValue
from domain.waitlist.conditions import (
    Conditions,
    choose,
    initial,
    needs_language,
    searchable,
)

ALL_RANGES = ("SDR", "HDR", "Dolby Vision")
SETTINGS_LANGUAGES = ("uk", "ru", "en")


def _wanted(**changes: object) -> Conditions:
    base = {
        "resolutions": ("1080p",),
        "ranges": ("SDR",),
        "sources": ("web-dl",),
        "languages": ("uk",),
        "auto_add": True,
    }
    return Conditions(**{**base, **changes})  # type: ignore[arg-type]


def test_initial_conditions_follow_min_quality_1080p() -> None:
    conditions = initial(languages=("uk", "ru"), min_quality="1080p", screeners=False)
    assert conditions.resolutions == ("1080p", "4K")


def test_initial_conditions_follow_min_quality_720p() -> None:
    conditions = initial(languages=("uk",), min_quality="720p", screeners=False)
    assert conditions.resolutions == ("720p", "1080p", "4K")


def test_initial_conditions_follow_min_quality_4k() -> None:
    conditions = initial(languages=("uk",), min_quality="4K", screeners=False)
    assert conditions.resolutions == ("4K",)


def test_initial_conditions_take_every_range() -> None:
    conditions = initial(languages=("uk",), min_quality="1080p", screeners=False)
    assert conditions.ranges == ALL_RANGES


def test_initial_conditions_skip_screeners_when_settings_forbid_them() -> None:
    conditions = initial(languages=("uk",), min_quality="1080p", screeners=False)
    assert conditions.sources == ("web-dl", "bluray", "remux")


def test_initial_conditions_take_screeners_when_settings_allow_them() -> None:
    conditions = initial(languages=("uk",), min_quality="1080p", screeners=True)
    assert conditions.sources == ("cam", "web-dl", "bluray", "remux")


def test_initial_conditions_take_languages_in_the_order_of_settings() -> None:
    conditions = initial(languages=("ru", "uk"), min_quality="1080p", screeners=False)
    assert conditions.languages == ("ru", "uk")


def test_initial_conditions_add_automatically() -> None:
    conditions = initial(languages=("uk",), min_quality="1080p", screeners=False)
    assert conditions.auto_add is True


def test_entries_from_before_the_update_do_not_add_automatically() -> None:
    conditions = initial(
        languages=("uk",), min_quality="1080p", screeners=False, auto_add=False
    )
    assert conditions.auto_add is False


def test_several_values_in_every_category_can_be_chosen() -> None:
    wanted = _wanted(
        resolutions=("720p", "4K"),
        ranges=("HDR", "Dolby Vision"),
        sources=("bluray", "remux"),
        languages=("uk", "en"),
    )
    chosen = choose(wanted, available=SETTINGS_LANGUAGES)
    assert (chosen.resolutions, chosen.ranges, chosen.sources, chosen.languages) == (
        ("720p", "4K"),
        ("HDR", "Dolby Vision"),
        ("bluray", "remux"),
        ("uk", "en"),
    )


def test_every_allowed_value_can_be_chosen() -> None:
    wanted = _wanted(
        resolutions=("720p", "1080p", "4K"),
        ranges=ALL_RANGES,
        sources=("cam", "web-dl", "bluray", "remux"),
    )
    assert choose(wanted, available=SETTINGS_LANGUAGES) == wanted


@pytest.mark.parametrize("field", ["resolutions", "ranges", "sources", "languages"])
def test_a_category_without_values_is_refused(field: str) -> None:
    with pytest.raises(InvalidValue) as refused:
        choose(_wanted(**{field: ()}), available=SETTINGS_LANGUAGES)
    assert refused.value.field == field


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("resolutions", "480p"),
        ("resolutions", "2160p"),
        ("ranges", "HDR10"),
        ("sources", "hdtv"),
    ],
)
def test_a_value_outside_the_category_is_refused(field: str, value: str) -> None:
    with pytest.raises(InvalidValue) as refused:
        choose(_wanted(**{field: (value,)}), available=SETTINGS_LANGUAGES)
    assert refused.value.field == field


def test_values_are_ordered_and_not_repeated() -> None:
    wanted = _wanted(resolutions=("4K", "720p", "4K"), ranges=("HDR", "SDR"))
    chosen = choose(wanted, available=SETTINGS_LANGUAGES)
    assert chosen.resolutions == ("720p", "4K")
    assert chosen.ranges == ("SDR", "HDR")


def test_chosen_languages_follow_the_order_of_settings() -> None:
    chosen = choose(_wanted(languages=("en", "uk")), available=SETTINGS_LANGUAGES)
    assert chosen.languages == ("uk", "en")


def test_a_language_outside_settings_is_refused() -> None:
    with pytest.raises(InvalidValue) as refused:
        choose(_wanted(languages=("uk", "de")), available=SETTINGS_LANGUAGES)
    assert refused.value.field == "languages"


def test_a_language_removed_from_settings_is_not_searched() -> None:
    conditions = _wanted(languages=("uk", "ru"))
    assert searchable(conditions, ("uk", "en")) == ("uk",)


def test_searched_languages_follow_the_order_of_settings() -> None:
    conditions = _wanted(languages=("uk", "ru"))
    assert searchable(conditions, ("ru", "uk")) == ("ru", "uk")


def test_a_language_added_to_settings_is_not_searched_for_old_entries() -> None:
    conditions = _wanted(languages=("uk",))
    assert searchable(conditions, ("uk", "en")) == ("uk",)


def test_entry_needs_a_language_when_settings_no_longer_have_any_of_its_own() -> None:
    conditions = _wanted(languages=("uk", "ru"))
    assert searchable(conditions, ("en",)) == ()
    assert needs_language(conditions, ("en",)) is True


def test_entry_does_not_need_a_language_while_one_is_left() -> None:
    assert needs_language(_wanted(languages=("uk", "ru")), ("ru",)) is False
