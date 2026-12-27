"""Ключ пошуку: той самий запит із тими самими налаштуваннями — той самий ключ."""

from typing import Any

from domain.search.reuse import reuse_key


def key(query: str = "Дюна", **changes: Any) -> str:
    settings: dict[str, Any] = {
        "languages": ("uk", "en"),
        "min_quality": "720p",
        "screeners": False,
        "disabled_trackers": frozenset(),
    }
    return reuse_key(query, **{**settings, **changes})


def test_same_query_gives_same_key() -> None:
    assert key("Дюна") == key("Дюна")


def test_case_of_query_does_not_matter() -> None:
    assert key("ДЮНА") == key("дюна")


def test_extra_spaces_in_query_do_not_matter() -> None:
    assert key("  дюна   2 ") == key("дюна 2")


def test_other_query_gives_other_key() -> None:
    assert key("Дюна 2") != key("Дюна")


def test_other_languages_give_other_key() -> None:
    assert key(languages=("uk",)) != key(languages=("uk", "en"))


def test_order_of_languages_gives_other_key() -> None:
    assert key(languages=("en", "uk")) != key(languages=("uk", "en"))


def test_other_min_quality_gives_other_key() -> None:
    assert key(min_quality="1080p") != key(min_quality="720p")


def test_screeners_give_other_key() -> None:
    assert key(screeners=True) != key(screeners=False)


def test_disabled_tracker_gives_other_key() -> None:
    assert key(disabled_trackers=frozenset({"Toloka"})) != key()


def test_disabled_trackers_do_not_depend_on_order_or_case() -> None:
    first = key(disabled_trackers=["Toloka", "RuTracker"])
    assert first == key(disabled_trackers=["rutracker", "TOLOKA"])


def test_other_limit_or_tv_gives_other_key() -> None:
    assert key(advice=(70, True, 100)) != key(advice=(70, False, 100))
    assert key(advice=(70, True, 100)) != key(advice=(50, True, 100))
    assert key(advice=(70, True, 100)) != key(advice=(70, True, 60))


def test_selected_title_does_not_depend_on_query_text() -> None:
    assert key("Дюна", title=("movie", 22, None)) == key(
        "dune 2021", title=("movie", 22, None)
    )


def test_other_selected_title_gives_other_key() -> None:
    assert key(title=("movie", 11, None)) != key(title=("movie", 22, None))


def test_same_id_of_other_kind_gives_other_key() -> None:
    assert key(title=("movie", 22, None)) != key(title=("tv", 22, None))


def test_other_selected_season_gives_other_key() -> None:
    assert key(title=("tv", 33, 1)) != key(title=("tv", 33, 2))


def test_selected_title_differs_from_text_only_search() -> None:
    assert key("Дюна", title=("movie", 22, None)) != key("Дюна")
