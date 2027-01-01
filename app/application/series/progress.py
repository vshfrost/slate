"""Серії сезону в журналі: скільки є, скільки має бути й чи можна оновлювати роздачу."""

from collections.abc import Sequence
from dataclasses import dataclass

from application.ports.media import CatalogUnavailable, TitleCatalog
from application.ports.searches import SearchRecord, SearchRow
from application.ports.torrent_files import STORED_LINK
from application.ports.torrents import TorrentFile
from application.ports.viewing import SeasonProgress
from domain.releases.library import series_entries
from domain.series.episode_count import pick_season
from domain.series.errors import (
    NoLink,
    NotUpdatable,
    SeasonComplete,
    TotalUnknown,
    WatchRefused,
)
from domain.series.series_check import SeriesInfo, analyze_series
from domain.series.updates import season_entries, seasons_of

# Чому стеження не ввімкнути: код причини в API картки й текст відмови.
MAGNET = "magnet"
OWN_TORRENT = "own_torrent"
COMPLETE = "complete"
TOTAL_UNKNOWN = "total_unknown"
NO_LINK = "no_link"
REPLACED = "replaced"


def update_link(row: SearchRow) -> tuple[str, str]:
    """Лінк, за яким топік віддає свіжий `.torrent`, і причина, чому його нема (`magnet`, `own_torrent`)."""
    if row.torrent_url:
        return row.torrent_url, ""
    if row.link.startswith(("http://", "https://")):
        return row.link, ""
    if row.link.startswith(STORED_LINK):
        return "", OWN_TORRENT
    return "", MAGNET


def refusal(progress: SeasonProgress | None) -> str | None:
    """Код причини, чому за цією роздачею не стежити; `None` — можна."""
    if progress is None or (not progress.update_url and not progress.block):
        return NO_LINK
    if progress.total is None:
        return TOTAL_UNKNOWN
    if progress.have >= progress.total:
        return COMPLETE
    return progress.block or (None if progress.update_url else NO_LINK)


def refused(reason: str) -> WatchRefused:
    """Відмова з кодом для API."""
    match reason:
        case "magnet":
            return NotUpdatable(
                "Magnet не оновлюється: топік не віддасть новішої роздачі"
            )
        case "own_torrent":
            return NotUpdatable("Власний .torrent не оновлюється: топіка нема")
        case "complete":
            return SeasonComplete("Усі серії сезону вже є")
        case "total_unknown":
            return TotalUnknown("Невідомо, скільки серій має бути")
        case _:
            return NoLink("Посилання для оновлення не збережено")


@dataclass(frozen=True, slots=True)
class SeasonAnalysis:
    """Що роздача каже про серії: сезон, кількість і чи сезон повний."""

    season: int
    seasons: set[int]  # сезони, що лежать у роздачі (збірка)
    series: SeriesInfo
    tmdb_id: int | None

    def progress(self, row: SearchRow) -> SeasonProgress:
        url, block = update_link(row)
        return SeasonProgress(
            season=self.season,
            have=self.series.have or 0,
            total=self.series.total,
            update_url=url,
            block=block,
        )


@dataclass(frozen=True, slots=True)
class Placed:
    """Файли роздачі й назва та рік, під якими їх кладе бібліотека."""

    files: Sequence[TorrentFile]
    name: str
    year: int | None


async def analyze_season(
    catalog: TitleCatalog, record: SearchRecord, row: SearchRow, placed: Placed
) -> SeasonAnalysis:
    files = placed.files
    found = series_entries(placed.name, placed.year, files, row.title)
    seasons = seasons_of(found)
    # Збірка кількох сезонів: сезон, який вибрала людина, а без вибору — останній.
    season = pick_season(seasons, record.season if record.chosen else None, row.title)
    ids = {entry.file_id for entry in season_entries(found, season)}
    paths = [f.path for f in files if f.id in ids]
    # Сумнівна роздача може бути іншим серіалом: кількість серій з каталогу їй не годиться.
    total = None if row.doubt else await _season_total(catalog, record, season)
    # 5000 — серіальна категорія Prowlarr: що це серіал, уже вирішено.
    series = analyze_series(row.title, 5000, paths, lambda _, __: total)
    match = record.match
    tmdb_id = match.tmdb_id if match is not None and match.kind == "tv" else None
    return SeasonAnalysis(
        season=season, seasons=seasons, series=series, tmdb_id=tmdb_id
    )


async def _season_total(
    catalog: TitleCatalog, record: SearchRecord, season: int
) -> int | None:
    """Скільки серій має сезон за каталогом; `None` — невідомо."""
    match = record.match
    if match is None or match.kind != "tv":
        return None
    try:
        return await catalog.season_episodes(match.tmdb_id, season)
    except CatalogUnavailable:
        return None
