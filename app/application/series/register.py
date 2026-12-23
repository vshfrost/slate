"""Після «▶️ Стрім» серіалу: чи стежити за роздачею."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from application.ports.clock import Clock
from application.ports.media import CatalogUnavailable, TitleCatalog
from application.ports.searches import SearchRecord, SearchRow
from application.ports.series import SeriesUnitOfWork, SeriesWatch
from application.series import replies
from application.series.status import refresh_running
from application.settings.desk import CurrentSettings
from domain.releases.library import TorrentFile, series_entries
from domain.releases.seasons import season_of
from domain.series.series_check import COMPLETE, INCOMPLETE, analyze_series
from domain.series.updates import season_entries, seasons_of


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamedSeries:
    """Щойно доданий на стрім серіал: торент, його файли й тека `.strm`."""

    watch_id: UUID
    info_hash: str
    files: Sequence[TorrentFile]
    name: str
    year: int | None


@dataclass(frozen=True, kw_only=True)
class RegisterSeries:
    uow: Callable[[], SeriesUnitOfWork]
    catalog: TitleCatalog
    clock: Clock
    settings: CurrentSettings

    async def execute(
        self, streamed: StreamedSeries, record: SearchRecord, row: SearchRow
    ) -> str:
        """Рядок для відповіді людині. Запис — лише неповний сезон з .torrent топіка.

        Нова роздача того самого сезону пише ті самі `.strm`, тож старий запис прибирається в будь-якому разі.
        """
        found = series_entries(streamed.name, streamed.year, streamed.files, row.title)
        seasons = seasons_of(found)
        # Збірка кількох сезонів: поповнюється останній.
        season = max(seasons) if len(seasons) > 1 else season_of(row.title)
        entries = season_entries(found, season)
        ids = {entry.file_id for entry in entries}
        paths = [f.path for f in streamed.files if f.id in ids]
        # Сумнівна роздача може бути іншим серіалом: кількість серій з каталогу їй не годиться.
        total = None if row.doubt else await self._season_total(record, season)
        tmdb_id = _tv_id(record)
        # 5000 — серіальна категорія Prowlarr: що це серіал, уже вирішено.
        series = analyze_series(row.title, 5000, paths, lambda _, __: total)
        watch = None
        if series.status != INCOMPLETE:
            line = (
                replies.complete(series.have or 0, series.total or 0)
                if series.status == COMPLETE
                else replies.unknown(series.have)
            )
        else:
            have, total = series.have or 0, series.total or 0
            url = _torrent_url(row)
            if not url:
                line = replies.not_updatable(have, total)
            else:
                times = (await self.settings.current()).series_times
                line = replies.watching(have, total, times)
                now = self.clock.now()
                watch = SeriesWatch(
                    id=streamed.watch_id,
                    info_hash=streamed.info_hash,
                    release_title=row.title,
                    torrent_url=url,
                    name=streamed.name,
                    year=streamed.year,
                    season=season,
                    have=have,
                    total=total,
                    added_at=now,
                    changed_at=now,
                    indexer=row.indexer,
                    tmdb_id=tmdb_id,
                )
        async with self.uow() as tx:
            for old in await tx.series.all():
                same_season = (old.name, old.year) == (
                    streamed.name,
                    streamed.year,
                ) and old.season in {season, *seasons}
                if old.info_hash == streamed.info_hash and watch is not None:
                    watch = replace(watch, fresh=old.fresh)
                if old.info_hash == streamed.info_hash or same_season:
                    await tx.series.remove(old.id)
            if watch is not None:
                await tx.series.add(watch)
            await tx.commit()
        await refresh_running(self.uow, self.catalog, tmdb_id)
        return line

    async def _season_total(self, record: SearchRecord, season: int) -> int | None:
        """Скільки серій має сезон за каталогом; `None` — невідомо."""
        match = record.match
        if match is None or match.kind != "tv":
            return None
        try:
            return await self.catalog.season_episodes(match.tmdb_id, season)
        except CatalogUnavailable:
            return None


def _tv_id(record: SearchRecord) -> int | None:
    match = record.match
    return match.tmdb_id if match is not None and match.kind == "tv" else None


def _torrent_url(row: SearchRow) -> str:
    """Лінк, за яким топік віддає свіжий .torrent; magnet незмінний, тож не годиться."""
    if row.torrent_url:
        return row.torrent_url
    return row.link if row.link.startswith(("http://", "https://")) else ""
