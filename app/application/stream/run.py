"""Задача «▶️ Стрім»: торент у TorrServer → `.strm` у бібліотеку Jellyfin → історія."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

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
from application.search import replies as search_replies
from application.series.register import RegisterSeries, StreamedSeries
from application.stream import replies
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
STREAM_CLEANUP_JOB = "stream_cleanup"
LOAD_SECONDS = 10.0
ADD_SECONDS = 10.0
FILES_LIMIT = timedelta(seconds=60)


class _Failed(Exception):
    """Стрім не додано; текст іде людині."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Added:
    info_hash: str
    title: str
    series: StreamedSeries | None  # None — фільм
    work: WorkFacts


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
            return

        row = record.rows[int(str(payload["number"])) - 1]
        added = await self._add(sent, record, row, self.library, view_id)
        if added is None:
            return

        work_id = None if self.works is None else await self.works.execute(added.work)
        now = self.clock.now()
        async with self.viewing() as tx:
            await tx.viewing.add_view(
                View(
                    id=view_id,
                    user_id=UserId.parse(str(payload["user_id"])),
                    title=added.title,
                    quality=history_quality(row),
                    tracker=row.indexer,
                    info_hash=added.info_hash,
                    watched_at=now,
                    series=added.series is not None,
                    work_id=work_id,
                    channel=Channel.parse(payload.get("channel")),
                    **release_facts(row),
                )
            )
            await tx.commit()
        if self.fulfilled is not None:
            await self.fulfilled(payload)
        await self.queue.enqueue(
            *measure_payload(view_id, added.info_hash, row, now),
            unique_key=f"measure:{view_id.hex}:0",
        )
        note = ""
        if added.series is not None:
            note = "\n" + await self.series.execute(added.series, record, row)
        try:
            await self.media_server.refresh()
        except MediaServerUnavailable:
            await self._say(sent, replies.added_without_refresh(added.title) + note)
            return
        await self._say(sent, replies.added(added.title) + note)

    async def cleanup(self, payload: Mapping[str, JsonValue]) -> None:
        """Прибирає з TorrServer торенти замінених стрімів."""
        raise NotImplementedError

    async def _say(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(sent, MessageEdit(text=text))

    async def _fail(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(
            sent, MessageEdit(text=text, notice=NoticeKind.ADD_FAILED)
        )

    async def _add(
        self,
        sent: SentMessage,
        record: SearchRecord,
        row: SearchRow,
        library: StrmLibrary,
        view_id: UUID,
    ) -> _Added | None:
        """Торент і `.strm` разом: без файлів торент, доданий цим викликом, прибирається."""
        ours = ""  # hash, який прибираємо, якщо `.strm` не записано
        written = False
        reason = ""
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
            await library.write(
                [
                    (e.path, stream_line(self.stream_base, info_hash, e.file_id))
                    for e in entries
                ]
            )
            written = True
            streamed = StreamedSeries(
                watch_id=view_id,
                info_hash=info_hash,
                files=files,
                name=safe_segment(library_name(names, row.title)),
                year=year,
            )
            result = _Added(
                info_hash=info_hash,
                title=title,
                series=streamed if series else None,
                work=resolved.work,
            )
        except (TorrentsUnavailable, LibraryUnavailable, _Failed) as error:
            reason = str(error)
        finally:
            # Також після несподіваного збою: торента без `.strm` не лишаємо.
            left_behind = False
            if ours and not written:
                try:
                    await self.streamer.remove(ours)
                except TorrentsUnavailable:
                    left_behind = True
        if result is None:
            await self._fail(sent, replies.failed(reason, left_behind=left_behind))
        return result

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
