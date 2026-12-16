"""Роздачі з індексатора: злиття двох пошуків, трейлери, рік із запиту (чисті функції)."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class FoundRelease:
    """Роздача, як її віддав індексатор. `link` — без apikey; `seeders < 0` — невідомо."""

    title: str
    indexer: str
    link: str
    size: int = 0
    seeders: int = -1
    leechers: int = 0
    category: int | None = None


def merge_releases(
    releases: Sequence[FoundRelease],
) -> tuple[list[FoundRelease], int]:
    """(роздачі без дублів, кількість трейлерів і семплів)."""
    return [], 0


def split_year(text: str, current_year: int) -> tuple[str, int | None]:
    """«Дюна 2021» → («Дюна», 2021)."""
    return text, None


def other_language(title: str) -> str:
    """Мова TMDB для другої назви."""
    return ""
