"""Скільки серій сезону є в роздачі: за файлами або за назвою (чисті функції).

Збірка кількох сезонів рахується за сезоном, який вибрала людина; не вибрала — за найбільшим.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from domain.releases.library import TorrentFile, series_entries
from domain.releases.seasons import season_of, title_episodes
from domain.series.updates import season_entries, seasons_of


@dataclass(frozen=True, slots=True)
class EpisodeCount:
    have: int
    total: int | None  # None — скільки має бути, невідомо
    source: Literal["files", "name"]


@dataclass(frozen=True, slots=True)
class SeasonFiles:
    """Сезон, який рахуємо, і що про нього кажуть файли."""

    season: int
    have: int
    named_total: int | None  # «з 10» у назві; для збірки кількох сезонів — None


def pick_season(seasons: set[int], chosen: int | None, title: str) -> int:
    """Збірка кількох сезонів: вибраний, якщо він у збірці, інакше найбільший; решта — за назвою."""
    if len(seasons) > 1:
        return chosen if chosen in seasons else max(seasons)
    return season_of(title)


def from_name(title: str) -> EpisodeCount | None:
    """«1-6 з 10» у назві; без цього кількість серій невідома."""
    named = title_episodes(title)
    return None if named is None else EpisodeCount(named[0], named[1], "name")


def season_files(
    title: str, files: Sequence[TorrentFile], chosen: int | None
) -> SeasonFiles | None:
    """Серії сезону за файлами; `None` — серій у файлах не розпізнано (фільм)."""
    entries = series_entries("", None, files, title)
    if not entries:
        return None
    seasons = seasons_of(entries)
    season = pick_season(seasons, chosen, title)
    named = title_episodes(title)
    return SeasonFiles(
        season=season,
        have=len(season_entries(entries, season)),
        named_total=named[1] if named and len(seasons) < 2 else None,  # noqa: PLR2004
    )
