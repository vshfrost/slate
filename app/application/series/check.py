"""Планова перевірка неповних серіалів: задача на кожен, заміна роздачі, мертві роздачі."""

import contextlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from uuid import UUID
from zoneinfo import ZoneInfo

from application.keep_torrent import keep_torrent
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import (
    LibraryUnavailable,
    MediaServer,
    MediaServerUnavailable,
    StrmLibrary,
)
from application.ports.media import TitleCatalog
from application.ports.messenger import (
    Messenger,
    NoticeKind,
    OutgoingMessage,
    Subject,
    SubjectKind,
)
from application.ports.probe import FileProbe, ProbeFailed
from application.ports.series import SeriesUnitOfWork, SeriesWatch
from application.ports.torrents import (
    Downloads,
    TorrentSource,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.search.replies import short_verdict
from application.search.trackers import is_disabled
from application.series import replies
from application.series.status import refresh_running
from application.settings.desk import CurrentSettings
from domain.jobs.cron import daily
from domain.releases.file_check import FileAnalysis, analyze
from domain.releases.library import StrmEntry, series_entries, stream_line
from domain.releases.ownership import CHECK_TITLE
from domain.series.updates import (
    dead_since,
    episodes_of,
    marked_title,
    season_entries,
    to_delete,
)

SERIES_SCAN_JOB = "series_scan"
SERIES_CHECK_JOB = "series_check"
SERIES_NOTIFY_JOB = "series_notify"
LOAD_SECONDS = 10.0
ADD_SECONDS = 10.0
FILES_SECONDS = 60.0
PROBE_SECONDS = 30.0


@dataclass(frozen=True, kw_only=True)
class ScanSeries:
    """За розкладом: по задачі на кожен серіал."""

    uow: Callable[[], SeriesUnitOfWork]
    queue: JobQueue
    clock: Clock
    settings: CurrentSettings

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        now = self.clock.now()
        # Ключ слота: повтор цієї задачі не ставить перевірки вдруге.
        current = await self.settings.current()
        zone = ZoneInfo(current.timezone)
        slot = max(cron.latest_slot(now, zone) for cron in daily(current.series_times))
        async with self.uow() as tx:
            watches = await tx.series.all()
        for watch in watches:
            await self.queue.enqueue(
                SERIES_CHECK_JOB,
                {"watch_id": watch.id.hex},
                unique_key=f"{SERIES_CHECK_JOB}:{watch.id.hex}:{slot.isoformat()}",
            )


@dataclass(frozen=True, kw_only=True)
class CheckSeries:
    """Перевірка одного серіалу. Повтор після збою безпечний."""

    uow: Callable[[], SeriesUnitOfWork]
    queue: JobQueue
    clock: Clock
    streamer: TorrentStreamer
    library: StrmLibrary | None  # None — теку `.strm` не задано
    stream_base: str
    media_server: MediaServer
    messenger: Messenger
    settings: CurrentSettings
    catalog: TitleCatalog
    probe: FileProbe | None = None  # None — дані файлу не читаємо
    downloads: Downloads | None = None  # None — скачані сезони не оновлюємо

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        async with self.uow() as tx:
            watch = await tx.series.get(UUID(hex=str(payload["watch_id"])))
        if watch is None:
            return
        # Вимкнений трекер: роздачу не питаємо, мертвою не рахуємо — вона чекає, доки його ввімкнуть.
        if is_disabled(
            watch.indexer, (await self.settings.current()).disabled_trackers
        ):
            return
        await refresh_running(self.uow, self.catalog, watch.tmdb_id)
        listed = await self.streamer.listed()
        source = await self._load(watch)
        present = watch.info_hash in listed
        # Magnet замість .torrent нічого не каже про топік: лишаємо як є.
        updated = (
            source is not None
            and source.content is not None
            and source.info_hash != watch.info_hash
        )
        if updated and source is not None:
            if present:
                await self._swap(watch, source, listed)
                return
            if source.info_hash in listed:
                # Заміна перервалась уже після прибирання старої: лишилось запамʼятати нову.
                now = self.clock.now()
                await self._save(
                    replace(
                        watch,
                        info_hash=source.info_hash,
                        changed_at=now,
                        checked_at=now,
                        dead_at=None,
                    )
                )
                return
        if not present:
            # Роздачу прибрали з TorrServer — стежити нема за чим.
            await self._forget(watch)
            return
        await self._unchanged(watch, listed[watch.info_hash], loaded=source is not None)

    async def notify(self, payload: Mapping[str, JsonValue]) -> None:
        """Окремою задачею: збій чату повторює лише повідомлення."""
        subject = None
        tmdb_id = payload.get("tmdb_id")
        if isinstance(tmdb_id, int):
            async with self.uow() as tx:
                work = await tx.works.by_tmdb("tv", tmdb_id)
            if work is not None:
                subject = Subject(SubjectKind.TITLE, str(work.id))
        await self.messenger.send(
            OutgoingMessage(
                title=str(payload["title"]),
                text=str(payload["text"]),
                subject=subject,
                notice=NoticeKind.EPISODES,
            )
        )

    async def _load(self, watch: SeriesWatch) -> TorrentSource | None:
        try:
            return await self.streamer.load(watch.torrent_url, LOAD_SECONDS)
        except TorrentsUnavailable:
            # Причину вже записав адаптер. Топік міг зникнути: тоді йде відлік мертвої роздачі.
            return None

    async def _entries(self, watch: SeriesWatch, info_hash: str) -> list[StrmEntry]:
        files = await self.streamer.files(info_hash, FILES_SECONDS)
        if not files:
            raise TorrentsUnavailable("TorrServer не віддав список файлів")
        return list(series_entries(watch.name, watch.year, files, watch.release_title))

    async def _swap(
        self, watch: SeriesWatch, source: TorrentSource, listed: Mapping[str, str]
    ) -> None:
        """Нова роздача замість старої. Стару прибираємо останньою; збій до `.strm` лишає все як було."""
        library = self._library()
        old, new = watch.info_hash, source.info_hash
        old_episodes = episodes_of(await self._entries(watch, old))
        old_marks = await self.streamer.viewed(old)
        title = listed[old]
        written = False
        try:
            await keep_torrent(self.streamer, source, title, ADD_SECONDS)
            entries = await self._entries(watch, new)
            if not entries:
                # Топік віддав щось без серій: стару роздачу не чіпаємо, `checked_at` не рухаємо.
                return
            analysis = await self._read(new)
            if analysis is not None and not analysis.video:
                # Відео нової роздачі не читається: стару не чіпаємо, `checked_at` не рухаємо.
                return
            new_episodes = episodes_of(entries)
            for episode, file_id in old_episodes.items():
                if file_id in old_marks and episode in new_episodes:
                    await self.streamer.mark_viewed(new, new_episodes[episode])
            await library.write(
                [
                    (e.path, stream_line(self.stream_base, new, e.file_id))
                    for e in entries
                ]
            )
            written = True
        finally:
            # Торент, що лежав від перевірки, ми вже взяли собі: теж прибираємо.
            if not written and listed.get(new) in (None, CHECK_TITLE):
                with contextlib.suppress(TorrentsUnavailable):
                    await self.streamer.remove(new)

        await self._switch(old, new, analysis)
        added = new_episodes.keys() - old_episodes.keys()
        marks = await self.streamer.viewed(new)
        fresh = tuple(
            episode
            for episode, file_id in new_episodes.items()
            if (episode in added or episode in watch.fresh) and file_id not in marks
        )
        have = len(season_entries(entries, watch.season))
        await self.streamer.rename(
            new, marked_title(title, fresh=len(fresh), dead=False)
        )
        # Лишились тільки серії, яких у новій роздачі нема.
        await library.remove(old)
        if added:
            # До прибирання старої: повтор після збою вже не побачить, що було нового.
            await self.queue.enqueue(
                SERIES_NOTIFY_JOB,
                {
                    "title": f"{watch.name} · S{watch.season:02d}",
                    "text": replies.new_episodes(len(added), have, watch.total),
                    "tmdb_id": watch.tmdb_id,
                },
                unique_key=f"{SERIES_NOTIFY_JOB}:{watch.id.hex}:{new}",
            )
        await self.streamer.remove(old)
        await self._refresh()
        if have >= watch.total:
            await self._forget(watch)
            return
        now = self.clock.now()
        await self._save(
            replace(
                watch,
                info_hash=new,
                have=have,
                fresh=fresh,
                changed_at=now,
                checked_at=now,
                dead_at=None,
            )
        )

    async def _read(self, info_hash: str) -> FileAnalysis | None:
        """Файл нової роздачі: найбільший у ній. `None` — прочитати не вдалося, дані файлу невідомі."""
        if self.probe is None:
            return None
        try:
            files = await self.streamer.files(info_hash, FILES_SECONDS)
            if not files:
                return None
            biggest = max(files, key=lambda f: f.length)
            url = self.streamer.stream_url(info_hash, biggest.id)
            data = await self.probe.probe(url, PROBE_SECONDS)
        except TorrentsUnavailable, ProbeFailed:
            return None
        return analyze(
            data.info,
            moov_at_end=data.moov_at_end,
            interleave_gap=data.interleave_gap,
        )

    async def _switch(self, old: str, new: str, analysis: FileAnalysis | None) -> None:
        """Запис журналу переходить на нову роздачу; повтор після збою нічого не міняє."""
        async with self.uow() as tx:
            await tx.viewing.switch_release(
                old,
                new,
                file=None if analysis is None else analysis.facts,
                check_verdict=None
                if analysis is None
                else short_verdict(analysis.verdict),
            )
            await tx.commit()

    async def _unchanged(self, watch: SeriesWatch, title: str, *, loaded: bool) -> None:
        """Топік той самий (чи не відповідає): переглянуті нові серії й вік роздачі."""
        now = self.clock.now()
        if to_delete(watch.dead_at, now):
            await self._delete(watch)
            return
        fresh = await self._unseen(watch)
        dead_at = dead_since(watch.changed_at, watch.dead_at, now)
        wanted = marked_title(title, fresh=len(fresh), dead=dead_at is not None)
        if wanted != title:
            await self.streamer.rename(watch.info_hash, wanted)
        await self._save(
            replace(
                watch,
                fresh=fresh,
                dead_at=dead_at,
                checked_at=now if loaded else watch.checked_at,
            )
        )

    async def _unseen(self, watch: SeriesWatch) -> tuple[str, ...]:
        if not watch.fresh:
            return ()
        episodes = episodes_of(await self._entries(watch, watch.info_hash))
        marks = await self.streamer.viewed(watch.info_hash)
        return tuple(
            e for e in watch.fresh if e in episodes and episodes[e] not in marks
        )

    async def _delete(self, watch: SeriesWatch) -> None:
        # Спершу `.strm`, потім торент: без доступу до теки торент лишається.
        await self._library().remove(watch.info_hash)
        await self.streamer.remove(watch.info_hash)
        await self._refresh()
        await self._forget(watch)

    def _library(self) -> StrmLibrary:
        if self.library is None or not self.stream_base:
            raise LibraryUnavailable("теку `.strm` чи адресу потоку не задано")
        return self.library

    async def _refresh(self) -> None:
        # Jellyfin побачить зміни й під час власного сканування.
        with contextlib.suppress(MediaServerUnavailable):
            await self.media_server.refresh()

    async def _save(self, watch: SeriesWatch) -> None:
        async with self.uow() as tx:
            await tx.series.update(watch)
            await tx.commit()

    async def _forget(self, watch: SeriesWatch) -> None:
        async with self.uow() as tx:
            await tx.series.remove(watch.id)
            await tx.commit()
