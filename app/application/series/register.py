"""Після «▶️ Стрім» серіалу: чи стежити за роздачею."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from application.ports.clock import Clock
from application.ports.media import TitleCatalog
from application.ports.searches import SearchRecord, SearchRow
from application.ports.series import SeriesUnitOfWork, SeriesWatch
from application.series import replies
from application.series.progress import REPLACED, Placed, analyze_season
from application.series.status import refresh_running
from application.settings.desk import CurrentSettings
from domain.releases.library import TorrentFile
from domain.series.series_check import COMPLETE, INCOMPLETE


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
        Стеження, що було ввімкнене, переходить на нову роздачу; коли вона не оновлюється — вимикається з причиною.
        """
        analysis = await analyze_season(
            self.catalog,
            record,
            row,
            Placed(streamed.files, streamed.name, streamed.year),
        )
        series, season = analysis.series, analysis.season
        progress = analysis.progress(row)
        tmdb_id = analysis.tmdb_id
        have, total = series.have or 0, series.total or 0
        incomplete = series.status == INCOMPLETE
        now = self.clock.now()
        watch = None
        if incomplete:
            watch = SeriesWatch(
                id=streamed.watch_id,
                info_hash=streamed.info_hash,
                release_title=row.title,
                torrent_url=progress.update_url,
                name=streamed.name,
                year=streamed.year,
                season=season,
                have=have,
                total=total,
                added_at=now,
                changed_at=now,
                indexer=row.indexer,
                tmdb_id=tmdb_id,
                enabled=bool(progress.update_url),
            )
        followed = False
        async with self.uow() as tx:
            for old in await tx.series.everything():
                same_season = (
                    (old.name, old.year) == (streamed.name, streamed.year)
                    or (tmdb_id is not None and old.tmdb_id == tmdb_id)
                ) and old.season in {season, *analysis.seasons}
                if old.info_hash == streamed.info_hash and watch is not None:
                    watch = replace(watch, fresh=old.fresh)
                if old.info_hash == streamed.info_hash or same_season:
                    followed = followed or old.enabled
                    await tx.series.remove(old.id)
            if watch is not None and not watch.enabled:
                # Нова роздача не оновлюється: стеження було, тож лишається вимкненим з поясненням.
                watch = replace(watch, off_reason=REPLACED) if followed else None
            if watch is not None:
                await tx.series.add(watch)
            await tx.viewing.set_progress(streamed.info_hash, progress)
            await tx.commit()
        await refresh_running(self.uow, self.catalog, tmdb_id)
        if series.status == COMPLETE:
            return replies.complete(have, total)
        if not incomplete:
            return replies.unknown(series.have)
        if progress.update_url:
            times = (await self.settings.current()).series_times
            return replies.watching(have, total, times)
        if followed:
            return replies.not_updatable(have, total) + replies.REPLACED_OFF
        return replies.not_updatable(have, total)
