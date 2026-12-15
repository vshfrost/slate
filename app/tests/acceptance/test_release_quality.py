"""Кроки для features/release_order.feature і features/release_picks.feature."""

from dataclasses import dataclass, field

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from domain.releases.chain_profile import ChainConfig, load_chain_config
from domain.releases.quality_sort import RankedRow, best_picks, sort_by_quality
from tests.support.releases import DUNE_4K, ranked

scenarios("features/release_order.feature", "features/release_picks.feature")


@dataclass(frozen=True)
class Entry(RankedRow):
    advice: str = ""

    @property
    def source(self) -> str:
        return self.release.source


@dataclass
class Catalog:
    env: dict[str, str] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    ordered: list[Entry] = field(default_factory=list)

    @property
    def cfg(self) -> ChainConfig:
        return load_chain_config(self.env)


def _entry(
    title: str, size_gb: float, seeders: int, tracker: str, advice: str
) -> Entry:
    row = ranked(title, size_gb, seeders, tracker)
    return Entry(row.release, row.seeders, row.size, advice)


@pytest.fixture
def catalog() -> Catalog:
    return Catalog()


@given(parsers.parse('в ланцюзі {name}="{value}"'))
def chain_setting(catalog: Catalog, name: str, value: str) -> None:
    catalog.env[name] = value


@given(parsers.parse('сім 4K-роздач Dune: Part Two з порадою "{advice}"'))
def dune_4k(catalog: Catalog, advice: str) -> None:
    catalog.entries += [_entry(*row, advice) for row in DUNE_4K]


@given(
    parsers.parse(
        'роздача "{title}" на трекері "{tracker}", {size:g} ГБ, {seeders:d} сідів, '
        'порада "{advice}"'
    )
)
def release_row(
    catalog: Catalog, title: str, tracker: str, size: float, seeders: int, advice: str
) -> None:
    catalog.entries.append(_entry(title, size, seeders, tracker, advice))


@when("роздачі впорядковано за якістю")
def order_by_quality(catalog: Catalog) -> None:
    catalog.ordered = sort_by_quality(catalog.entries, catalog.cfg)


def _seeders(rows: list[Entry]) -> str:
    return ", ".join(str(row.seeders) for row in rows)


@then(parsers.parse('сідери за порядком видачі: "{expected}"'))
def seeders_order(catalog: Catalog, expected: str) -> None:
    assert _seeders(catalog.ordered) == expected


@then(parsers.parse("першою за порядком іде роздача з {seeders:d} сідами"))
def first_row(catalog: Catalog, seeders: int) -> None:
    assert catalog.ordered[0].seeders == seeders


@then(parsers.parse("⭐ — роздача з {seeders:d} сідами"))
def star_is(catalog: Catalog, seeders: int) -> None:
    star, _ = best_picks(catalog.ordered)
    assert star is not None
    assert star.seeders == seeders


@then(parsers.parse("📀 — роздача з {seeders:d} сідами"))
def disc_is(catalog: Catalog, seeders: int) -> None:
    _, disc = best_picks(catalog.ordered)
    assert disc is not None
    assert disc.seeders == seeders


@then("⭐ немає")
def no_star(catalog: Catalog) -> None:
    assert best_picks(catalog.ordered)[0] is None


@then("📀 немає")
def no_disc(catalog: Catalog) -> None:
    assert best_picks(catalog.ordered)[1] is None


@then(parsers.parse("у видачі {count:d} роздач"))
def row_count(catalog: Catalog, count: int) -> None:
    assert len(catalog.ordered) == count
