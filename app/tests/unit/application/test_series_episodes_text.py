"""Текст про нові серії: точні номери, без повторів, за зростанням; стискаються лише безперервні."""

from application.series.replies import episodes_headline


def test_one_episode_is_named_in_singular() -> None:
    assert episodes_headline(2, [7]) == "Сезон 2, нова серія 7"


def test_consecutive_episodes_are_one_range() -> None:
    assert episodes_headline(2, [5, 6]) == "Сезон 2, нові серії 5–6"


def test_episodes_with_gaps_are_listed_one_by_one() -> None:
    assert episodes_headline(120, [3, 7, 10]) == "Сезон 120, нові серії 3, 7 та 10"


def test_repeated_numbers_are_dropped_and_order_is_ascending() -> None:
    assert episodes_headline(2, [6, 5, 6, 5]) == "Сезон 2, нові серії 5–6"


def test_a_repeated_single_number_stays_singular() -> None:
    assert episodes_headline(2, [7, 7]) == "Сезон 2, нова серія 7"


def test_only_the_continuous_part_is_compressed() -> None:
    assert episodes_headline(1, [7, 1, 2, 3]) == "Сезон 1, нові серії 1–3 та 7"


def test_two_ranges_are_joined_with_and() -> None:
    assert episodes_headline(1, [1, 2, 3, 7, 8]) == "Сезон 1, нові серії 1–3 та 7–8"
