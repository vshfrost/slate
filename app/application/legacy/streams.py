"""Перенесення живих стрімів старого TorrServer: `.strm` у бібліотеку й hash у запис історії.

Старий стан уже лежить у TorrServer slate (скопійована база): його тут лише читають. Торент, hash якого є в
історії, вже перенесений чи доданий у slate, тож повторний запуск його не чіпає й прибране не повертає.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from application.legacy.import_legacy import legacy_id
from application.legacy.old_works import OldWorks, keep_note
from application.ports.clock import Clock
from application.ports.legacy import (
    LegacyStrmLibrary,
    LegacyUnitOfWork,
    SavedTorrent,
    SavedTorrents,
)
from application.ports.library import (
    LibraryUnavailable,
    MediaServer,
    MediaServerUnavailable,
)
from application.ports.media import CatalogUnavailable
from application.ports.series import SeriesWatch
from application.ports.torrents import TorrentFile, TorrentsUnavailable
from application.ports.viewing import UnhashedView, View
from application.stream.naming import is_series
from domain.identity.ids import UserId
from domain.releases.library import (
    StrmEntry,
    entries_season,
    episode_season,
    feature_files,
    library_name,
    movie_entries,
    release_year,
    safe_segment,
    series_entries,
    stream_line,
)
from domain.releases.ownership import CHECK_TITLE
from domain.releases.seasons import SEASON
from domain.releases.stream_title import WorkNames
from domain.series.updates import plain_title
from domain.works.match import same_release
from domain.works.record_title import read_record_title
from domain.works.release_head import release_head
from domain.works.work import Work, WorkFacts

# Скільки чекати на файли однієї роздачі, с.
REVIVE_SECONDS = 60.0
_NO_FILES = "TorrServer не віддав список файлів"
_NO_VIDEO = "у роздачі нема відеофайлів"
_NO_EPISODES = "у роздачі не впізнано жодної серії"
_TAKEN = ".strm уже веде на іншу роздачу"


@dataclass(slots=True)
class StreamsReport:
    moved: int = 0  # стрімів отримали `.strm`
    present: int = 0  # hash уже в історії
    failed: list[str] = field(default_factory=list)  # «назва — причина»
    library_stale: bool = False  # Jellyfin не перечитав бібліотеки
    stopped: str = ""  # чому перенесення обірвалось


@dataclass(frozen=True, kw_only=True)
class _Release:
    """Що відомо про торент до запису: запис історії, стеження, твір, тека й файли `.strm`."""

    record: UnhashedView | None
    watch: SeriesWatch | None
    stored: Work | None  # твір, який запис історії вже має
    facts: WorkFacts | None  # знайдений у каталозі
    name: str
    year: int | None
    series: bool
    entries: tuple[StrmEntry, ...]


@dataclass(frozen=True, kw_only=True)
class TransferStreams:
    uow: Callable[[], LegacyUnitOfWork]
    torrents: SavedTorrents
    library: LegacyStrmLibrary
    stream_base: str
    media_server: MediaServer
    old_works: OldWorks
    clock: Clock
    author: UserId | None  # slate без Telegram: нові записи належать йому

    async def execute(self, saved: Sequence[SavedTorrent]) -> StreamsReport:
        """Кожен торент переноситься окремо: перерване доводить до кінця повторний запуск."""
        async with self.uow() as tx:
            history = {
                a.info_hash.lower() for a in await tx.wall.additions() if a.info_hash
            }
            watched = {w.info_hash for w in await tx.series.everything()}
        # Спершу роздачі, за якими стежимо, далі новіші: за ними лишається `.strm` фільму чи серії.
        # Мітки старого агента («🆕 +N», «❗») — не частина назви; у TorrServer вона лишається як є.
        queue = sorted(
            (
                replace(t, title=plain_title(t.title))
                for t in saved
                if t.title != CHECK_TITLE
            ),
            key=lambda t: (
                t.info_hash in watched,
                t.added_at or datetime.min.replace(tzinfo=UTC),
            ),
            reverse=True,
        )
        report = StreamsReport()
        for torrent in queue:
            if torrent.info_hash in history:
                report.present += 1
                continue
            try:
                problem = await self._transfer(torrent)
            except (
                TorrentsUnavailable,
                LibraryUnavailable,
                CatalogUnavailable,
            ) as error:
                report.stopped = str(error)
                break
            if problem:
                report.failed.append(
                    f"{torrent.title or torrent.info_hash} — {problem}"
                )
            else:
                report.moved += 1
        if report.moved:
            try:
                await self.media_server.refresh()
            except MediaServerUnavailable:
                report.library_stale = True
        return report

    async def _transfer(self, torrent: SavedTorrent) -> str:
        """Порожньо — `.strm` записано, інакше чому ні."""
        files = await self.torrents.files(torrent.info_hash, REVIVE_SECONDS)
        if not files:
            # Зниклий TorrServer — не мертва роздача: тоді перенесення зупиняється.
            await self.torrents.listed()
            return _NO_FILES
        release = await self._release(torrent, files)
        if not release.entries:
            return _NO_EPISODES if release.series else _NO_VIDEO
        return await self._publish(torrent, release)

    async def _release(
        self, torrent: SavedTorrent, files: Sequence[TorrentFile]
    ) -> _Release:
        async with self.uow() as tx:
            watch = next(
                (
                    w
                    for w in await tx.series.everything()
                    if w.info_hash == torrent.info_hash
                ),
                None,
            )
            record = next(
                (
                    r
                    for r in await tx.viewing.unhashed_streams()
                    if same_release(
                        torrent.title,
                        torrent.size,
                        r.title,
                        r.original_title or "",
                        r.release_size,
                    )
                ),
                None,
            )
            stored = (
                None
                if record is None or record.work_id is None
                else await tx.works.get(record.work_id)
            )
        recorded = "" if record is None else record.original_title or record.title
        # Назва, з якої видно сезон файлів без `SxxEyy`.
        numbered_by = (
            watch.release_title
            if watch
            else next(
                (t for t in (torrent.title, recorded) if SEASON.search(t)),
                torrent.title,
            )
        )
        series = (
            watch is not None
            or (record is not None and record.series)
            or any(is_series(t) for t in (torrent.title, recorded))
            or (stored is not None and stored.kind == "tv")
            or _many_episodes(files)
        )
        facts = None
        if stored is None:
            for title in (torrent.title, "" if record is None else record.title):
                if title and (facts := await self.old_works.find(title, series=series)):
                    break
        known = stored or facts
        series = series or (known is not None and known.kind == "tv")
        if known is not None and known.tmdb_id is not None:
            names = WorkNames(known.title, known.other_title)
            name, year = library_name(names, torrent.title), known.year
        elif watch is not None:
            name, year = watch.name, watch.year
        else:
            title = torrent.title or recorded or files[0].path
            name = library_name(WorkNames(), title)
            year = release_year(title) or release_year(recorded)
        entries = (
            series_entries(name, year, files, numbered_by)
            if series
            else movie_entries(name, year, files)
        )
        return _Release(
            record=record,
            watch=watch,
            stored=stored,
            facts=facts,
            name=name,
            year=year,
            series=series,
            entries=entries,
        )

    async def _publish(self, torrent: SavedTorrent, release: _Release) -> str:
        """`.strm`, запис історії, стеження й твір; наявний `.strm` іншої роздачі лишається."""
        info_hash = torrent.info_hash
        folders = sorted({e.path[:-1] for e in release.entries})
        async with self.uow() as tx:
            await tx.viewing.lock_scope(["/".join(f) for f in folders])
            taken = await self.library.linked([e.path for e in release.entries])
            free = [
                e for e in release.entries if taken.get(e.path, info_hash) == info_hash
            ]
            if free:
                await self.library.write(
                    [
                        (e.path, stream_line(self.stream_base, info_hash, e.file_id))
                        for e in free
                    ]
                )
            work = await self._record(tx, torrent, release)
            watch = release.watch
            if watch is not None and free:
                # Оновлення роздачі пише в ту саму теку, що й перенесення.
                await tx.series.update(
                    replace(
                        watch,
                        name=safe_segment(release.name),
                        year=release.year,
                        tmdb_id=watch.tmdb_id
                        or (release.facts.tmdb_id if release.facts else None),
                    )
                )
            await tx.commit()
        if work is not None:
            await self.old_works.works.queue_poster(work)
        return "" if free else _TAKEN

    async def _record(
        self, tx: LegacyUnitOfWork, torrent: SavedTorrent, release: _Release
    ) -> Work | None:
        """Запис історії з hash: знайдений старий або новий. Повертає твір, якому потрібен постер."""
        record, info_hash = release.record, torrent.info_hash
        season = entries_season(release.entries) if release.series else None
        title = torrent.title or info_hash
        facts = release.facts
        if facts is None and release.stored is None:
            facts = _nameless(torrent, release)
        work = None if facts is None else await self.old_works.works.link(tx, facts)
        if work is not None:
            # Нотатка тайтла, що мав лише назву запису, переходить до твору.
            name = work.title if record is None else release_head(record.title)[0]
            await keep_note(tx, name, work)
        if record is not None:
            await tx.viewing.bind_stream(
                record.id, info_hash, series=release.series, season=season
            )
            # Твір без id старому запису не пишемо: файл відповідностей ще може його назвати.
            if work is not None and release.facts is not None:
                await tx.viewing.set_work(record.id, work.id)
            return work
        await tx.viewing.add_view(
            View(
                id=legacy_id("stream", info_hash),
                user_id=self.author or UserId(legacy_id("nobody")),
                title=title,
                quality="",
                tracker="",
                info_hash=info_hash,
                watched_at=torrent.added_at or self.clock.now(),
                original_title=torrent.title or None,
                release_size=torrent.size or None,
                series=release.series,
                season=season,
                work_id=None if work is None else work.id,
            )
        )
        return work


def _nameless(torrent: SavedTorrent, release: _Release) -> WorkFacts | None:
    """Твір без id лише заради афіші старого TorrServer: стіна знаходить його за назвою тайтла."""
    # Копію постера slate завантажує лише через https.
    if not torrent.poster.startswith("https://"):
        return None
    if release.record is not None:
        title, other = release_head(release.record.title)[0], ""
    else:
        names = read_record_title(torrent.title).names or (release.name,)
        title, other = names[0], names[1] if len(names) > 1 else ""
    return WorkFacts(
        kind="tv" if release.series else "movie",
        title=title,
        other_title=other,
        year=release.year,
        poster_url=torrent.poster,
    )


def _many_episodes(files: Sequence[TorrentFile]) -> bool:
    """Кілька файлів з номером «S01E02» — серіал, хоч назва цього не каже."""
    numbered = (
        episode_season(f.path.rsplit("/", 1)[-1]) is not None
        for f in feature_files(files)
    )
    return sum(numbered) > 1
