"""Чи знайдений твір — той, що просила людина: назва й рік запиту проти каталогу."""

from dataclasses import dataclass

from domain.waitlist.confirm_title import sure_match


@dataclass(frozen=True)
class Found:
    title: str
    year: int | None


DUNE_2021 = Found("Дюна", 2021)
DUNE_1984 = Found("Дюна", 1984)


def test_matching_title_and_year_is_sure() -> None:
    assert sure_match("Дюна", 2021, [DUNE_2021]) == DUNE_2021


def test_title_case_does_not_matter() -> None:
    assert sure_match("дюна", 2021, [DUNE_2021]) == DUNE_2021


def test_other_year_than_asked_is_not_sure() -> None:
    assert sure_match("Дюна", 2020, [DUNE_2021]) is None


def test_no_year_asked_single_exact_title_is_sure() -> None:
    assert (
        sure_match("Дюна", None, [Found("Дюна: частина друга", 2024), DUNE_2021])
        == DUNE_2021
    )


def test_no_year_asked_two_exact_titles_are_not_sure() -> None:
    assert sure_match("Дюна", None, [DUNE_1984, DUNE_2021]) is None


def test_asked_year_tells_same_named_works_apart() -> None:
    assert sure_match("Дюна", 1984, [DUNE_2021, DUNE_1984]) == DUNE_1984


def test_no_exact_title_is_not_sure() -> None:
    assert sure_match("Діно", None, [Found("Динозавр", 2000)]) is None


def test_empty_catalog_gives_nothing() -> None:
    assert sure_match("Дюна", 2021, []) is None
