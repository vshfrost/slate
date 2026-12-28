"""Задача «▶️ Стрім»: торент у TorrServer → `.strm` у бібліотеку Jellyfin → історія."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from application.keep_torrent import keep_torrent
from application.one_version import OneVersion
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
    MessageEdit,
    Messenger,
    NoticeKind,
    SentMessage,
)
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.torrents import (
    TorrentFile,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.viewing import View, ViewingUnitOfWork
from application.ports.waitlist import WaitFailed
from application.search import replies as search_replies
from application.series.register import RegisterSeries, StreamedSeries
from application.stream import replies
from application.stream.cleanup import StreamCleanup
from application.stream.jobs import STREAM_CLEANUP_JOB
from application.stream.measure import measure_payload
from application.stream.naming import (
    files_refusal,
    history_quality,
    is_series,
    named_by_files,
    release_facts,
    release_title,
    release_work,
    verify_files,
)
from application.works.link import LinkWork
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.library import (
    StrmEntry,
    entries_season,
    feature_files,
    library_name,
    movie_entries,
    safe_segment,
    series_entries,
    stream_line,
)
from domain.releases.ownership import CHECK_TITLE
from domain.releases.stream_title import WorkNames
from domain.search.file_names import FilesVerdict
from domain.works.work import WorkFacts

STREAM_JOB = "stream"
LOAD_SECONDS = 10.0
ADD_SECONDS = 10.0
FILES_LIMIT = timedelta(seconds=60)
CLEANUP_RETRY = timedelta(minutes=1)


def _replaces(payload: Mapping[str, JsonValue]) -> bool:
    """Стрім замінює версію за рішенням листа очікування."""
    auto = payload.get("auto")
    return isinstance(auto, dict) and bool(auto.get("replaces"))


class _Failed(Exception):
    """Стрім не додано; текст іде людині."""


@dataclass(frozen=True, slots=True)
class _Refused:
    """Чому стрім не додано: текст для людини, чи лишився торент і чи роздача не читається."""

    reason: str
    left_behind: bool
    unreadable: bool  # роздача не читається, а не сервіс недоступний


@dataclass(slots=True)
class _Published:
    library: StrmLibrary
    hold: bool = False  # заміна з листа очікування: торенти старих стрімів лишаються до кінця перевірки
    written: bool = False  # `.strm` записано: торент без нього більше не лишається


@dataclass(frozen=True, slots=True, kw_only=True)
class _Added:
    info_hash: str
    title: str
    series: StreamedSeries | None  # None — фільм


@dataclass(frozen=True, kw_only=True)
class StreamRelease:
    searches: Callable[[], SearchUnitOfWork]
    viewing: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    catalog: TitleCatalog
    streamer: TorrentStreamer
    library: StrmLibrary | None  # None — теку `.strm` не задано
    stream_base: str  # порожньо — адресу потоку не задано
    media_server: MediaServer
    series: RegisterSeries
    # Прибирає запис листа очікування, коли роздачу додано.
    fulfilled: Callable[[Mapping[str, JsonValue]], Awaitable[None]] | None = None
    works: LinkWork | None = None  # без нього додавання не звʼязується з твором
    one_version: OneVersion | None = None  # без нього скачане стрім не замінює
    # Записує в лист очікування, чому роздачу не додано (текст, чи вона не читається).
    failed: WaitFailed | None = None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повторне виконання (після збою) переписує ті самі файли й не дублює історію."""
        sent = SentMessage(str(payload["message_id"]))
        view_id = UUID(str(payload["view_id"]))
        async with self.searches() as tx:
            record = await tx.searches.get(UUID(str(payload["search_id"])))
        if record is None or self.clock.now() - record.created_at >= SEARCH_TTL:
            expired = search_replies.search_expired()
            await self.messenger.edit(
                sent, MessageEdit(title=expired.title, text=expired.text)
            )
            return
        if self.library is None or not self.stream_base:
            await self._fail(sent, replies.NOT_CONFIGURED)
            await self._report(payload, replies.NOT_CONFIGURED, refuse=False)
            return

        row = record.rows[int(str(payload["number"])) - 1]
        now = self.clock.now()
        view = View(
            id=view_id,
            user_id=UserId.parse(str(payload["user_id"])),
            title="",
            quality=history_quality(row),
            tracker=row.indexer,
            info_hash="",
            watched_at=now,
            channel=Channel.parse(payload.get("channel")),
            **release_facts(row),
        )
        added = await self._add(
            record, row, self.library, view, hold=_replaces(payload)
        )
        if isinstance(added, _Refused):
            await self._fail(
                sent, replies.failed(added.reason, left_behind=added.left_behind)
            )
            await self._report(payload, added.reason, refuse=added.unreadable)
            return

        if self.fulfilled is not None:
            await self.fulfilled({**payload, "info_hash": added.info_hash})
        await self.queue.enqueue(
            *measure_payload(view_id, added.info_hash, row, now),
            unique_key=f"measure:{view_id.hex}:0",
        )
        note = ""
        if added.series is not None:
            note = "\n" + await self.series.execute(added.series, record, row)
        # Заміна з листа очікування: стару прибирає `AutoDone`, коли Jellyfin побачить нову (до того її ще можна повернути).
        replacing = _replaces(payload)
        if not replacing and not await self._clean_replaced():
            await self.queue.enqueue(
                STREAM_CLEANUP_JOB,
                {},
                unique_key=f"{STREAM_CLEANUP_JOB}:{view_id.hex}",
                run_at=self.clock.now() + CLEANUP_RETRY,
            )
            note += "\n" + replies.OLD_NOT_REMOVED
        # Скачане, яке стрім покриває, прибирається лише тепер, коли `.strm` уже записано.
        # Власний `.torrent` про заміну не питає, тож скачаного не торкається.
        if (
            self.one_version is not None
            and "torrent_file" not in payload
            and not replacing
        ):
            await self.one_version.after_stream(added.info_hash)
        try:
            await self.media_server.refresh()
        except MediaServerUnavailable:
            await self._say(sent, replies.added_without_refresh(added.title) + note)
            return
        await self._say(sent, replies.added(added.title) + note)

    async def cleanup(self, payload: Mapping[str, JsonValue]) -> None:
        """Прибирає з TorrServer торенти замінених стрімів; збій повторює черга."""
        if not await self._clean_replaced():
            raise TorrentsUnavailable("TorrServer не відповідає")

    async def _clean_replaced(self) -> bool:
        """Торенти замінених стрімів із TorrServer; `False` — комусь не вдалося, мітка лишилась."""
        return await StreamCleanup(
            viewing=self.viewing, streamer=self.streamer, library=self.library
        )()

    async def _say(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(sent, MessageEdit(text=text))

    async def _fail(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(
            sent, MessageEdit(text=text, notice=NoticeKind.ADD_FAILED)
        )

    async def _add(
        self,
        record: SearchRecord,
        row: SearchRow,
        library: StrmLibrary,
        view: View,
        *,
        hold: bool = False,
    ) -> _Added | _Refused:
        """Торент, `.strm` і запис журналу разом.

        Без файлів торент, доданий цим викликом, прибирається. Попередня роздача того самого фільму чи сезону
        позначається заміненою в тій самій транзакції, що записує `.strm`: стара лишається, поки нова не записана.
        """
        ours = ""  # hash, який прибираємо, якщо `.strm` не записано
        state = _Published(library, hold)
        reason = ""
        unreadable = False  # роздача не читається, а не сервіс недоступний
        result: _Added | None = None
        try:
            # Без списку не знаємо, чи був торент: тоді нічого не додаємо.
            present = await self.streamer.listed()
            source = await self.streamer.load(row.link, LOAD_SECONDS)
            info_hash = source.info_hash
            resolved = await release_work(self.catalog, record, row)
            names, year = resolved.names, resolved.year
            title = release_title(row, names, year)
            series = (
                record.match is not None and record.match.kind == "tv"
            ) or is_series(row.title)
            existing = present.get(info_hash)
            if existing is None or existing == CHECK_TITLE:
                ours = info_hash
            else:
                # Торент людини: звіряємо, ще нічого в ньому не чіпаючи.
                await self._files(info_hash, record, row, series)
            await keep_torrent(self.streamer, source, title, ADD_SECONDS)
            files, verdict = await self._files(info_hash, record, row, series)
            named = named_by_files(row, verdict)
            if named != row:
                added_as = title
                resolved = await release_work(self.catalog, record, named)
                names, year = resolved.names, resolved.year
                title = release_title(named, names, year)
                if ours or existing == added_as:
                    await self.streamer.rename(info_hash, title)
            entries = self._entries(files, row, names, year, series)
            await self.streamer.preload(info_hash, entries[0].file_id)
            published = replace(view, title=title, info_hash=info_hash, series=series)
            await self._publish(entries, published, resolved.work, state)
            streamed = StreamedSeries(
                watch_id=view.id,
                info_hash=info_hash,
                files=files,
                name=safe_segment(library_name(names, row.title)),
                year=year,
            )
            result = _Added(
                info_hash=info_hash,
                title=title,
                series=streamed if series else None,
            )
        except (TorrentsUnavailable, LibraryUnavailable, _Failed) as error:
            reason = str(error)
            unreadable = isinstance(error, _Failed)
        finally:
            # Також після несподіваного збою: торента без `.strm` не лишаємо.
            left_behind = False
            if ours and not state.written:
                try:
                    await self.streamer.remove(ours)
                except TorrentsUnavailable:
                    left_behind = True
        if result is None:
            return _Refused(reason, left_behind, unreadable)
        return result

    async def _report(
        self, payload: Mapping[str, JsonValue], reason: str, *, refuse: bool
    ) -> None:
        """Лист очікування дізнається, чому роздачу не додано."""
        if self.failed is not None:
            await self.failed(payload, reason, refuse)

    async def _publish(
        self,
        entries: tuple[StrmEntry, ...],
        view: View,
        work: WorkFacts,
        state: _Published,
    ) -> None:
        """`.strm` і запис журналу: стара роздача замінена тоді, коли нова вже записана."""
        work_id = None if self.works is None else await self.works.execute(work)
        folders = sorted({e.path[:-1] for e in entries})
        published = replace(
            view,
            work_id=work_id,
            season=entries_season(entries) if view.series else None,
        )
        async with self.viewing() as tx:
            # Дві заміни одного фільму чи сезону йдуть по черзі, а не наперегони.
            await tx.viewing.lock_scope(["/".join(f) for f in folders])
            before = await state.library.write(
                [
                    (
                        e.path,
                        stream_line(self.stream_base, view.info_hash, e.file_id),
                    )
                    for e in entries
                ],
                replacing=folders,
            )
            state.written = True
            await self._supersede(tx, state, before, published)
            await tx.viewing.add_view(published)
            await tx.commit()

    async def _supersede(
        self,
        tx: ViewingUnitOfWork,
        state: _Published,
        before: Mapping[tuple[str, ...], str],
        view: View,
    ) -> None:
        """Стріми, яких витіснила нова роздача, — замінені; їхні торенти прибере `_clean_replaced`.

        `state.hold` — заміна з листа очікування: торенти старих стрімів лишаються, поки `AutoDone` не завершить заміну.
        """
        old = set(before.values())
        # Повтор після збою: `.strm` уже нові, а старий стрім ще активний у журналі.
        if view.work_id is not None and (view.season is not None or not view.series):
            old |= await tx.viewing.active_stream_hashes(
                work_id=view.work_id, season=view.season
            )
        old.discard(view.info_hash.lower())
        # Збірка кількох сезонів, з якої замінено лише один: решта `.strm` ще веде на неї.
        old = {h for h in old if not await state.library.in_use(h)}
        await tx.viewing.replace_streams(old, at=view.watched_at, hold=state.hold)
        await tx.viewing.finish_cleanup(view.info_hash)

    async def _files(
        self, info_hash: str, record: SearchRecord, row: SearchRow, series: bool
    ) -> tuple[list[TorrentFile], FilesVerdict]:
        """Файли торента, які не суперечать вибраному твору."""
        files = await self.streamer.files(info_hash, FILES_LIMIT.total_seconds())
        if not files:
            raise _Failed(replies.NO_FILES)
        videos = feature_files(files)
        if videos and not series:
            videos = [max(videos, key=lambda f: f.length)]  # лише він піде в `.strm`
        verdict = await verify_files(
            self.catalog,
            record,
            row,
            [f.path for f in videos],
            self.clock.now().year,
        )
        if refusal := files_refusal(verdict):
            raise _Failed(refusal)
        return files, verdict

    def _entries(
        self,
        files: list[TorrentFile],
        row: SearchRow,
        names: WorkNames,
        year: int | None,
        series: bool,
    ) -> tuple[StrmEntry, ...]:
        name = library_name(names, row.title)
        if series:
            entries = series_entries(name, year, files, row.title)
        else:
            entries = movie_entries(name, year, files)
        if not entries:
            raise _Failed(replies.NO_EPISODES if series else replies.NO_VIDEO)
        return entries
