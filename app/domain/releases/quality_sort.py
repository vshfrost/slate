"""Порядок за якістю і вибір ⭐ / 📀 (заглушка: реалізація в наступному коміті)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from domain.releases.chain_profile import ChainConfig
from domain.releases.release_parse import ParsedRelease


@dataclass(frozen=True, slots=True)
class RankedRow:
    release: ParsedRelease
    seeders: int
    size: int


class Advised(Protocol):
    @property
    def advice(self) -> str: ...

    @property
    def source(self) -> str: ...


def quality_key(
    row: RankedRow, cfg: ChainConfig
) -> tuple[int, int, int, bool, int, int]:
    return (0, 0, 0, False, 0, 0)


def sort_by_quality[T: RankedRow](rows: Sequence[T], cfg: ChainConfig) -> list[T]:
    return list(rows)


def best_picks[T: Advised](picks: Sequence[T]) -> tuple[T | None, T | None]:
    return None, None
