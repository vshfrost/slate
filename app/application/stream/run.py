"""Задача «▶️ Стрім»: торент у TorrServer → `.strm` у бібліотеку Jellyfin → історія."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import (
    LibraryUnavailable,
    MediaServer,
    MediaServerUnavailable,
    StrmLibrary,
)
from application.ports.media import CatalogUnavailable, TitleCatalog, WorkDetails
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from application.ports.viewing import View, ViewingUnitOfWork
from application.search import replies as search_replies
from application.stream import replies
from application.stream.measure import measure_payload
from domain.identity.ids import UserId
from domain.releases.library import (
    StrmEntry,
    library_name,
    movie_entries,
    release_year,
    series_entries,
    stream_line,
)
from domain.releases.ownership import CHECK_TITLE
from domain.releases.release_parse import parse_release
from domain.releases.seasons import SEASON, title_episodes
from domain.releases.stream_title import StreamRow, WorkNames, build_title
from domain.search.releases import other_language

STREAM_JOB = "stream"
LOAD_SECONDS = 10.0
ADD_SECONDS = 10.0
FILES_LIMIT = timedelta(seconds=60)


class _Failed(Exception):
    """Стрім не додано; текст іде людині."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Added:
    info_hash: str
    title: str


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
            await self._say(sent, replies.NOT_CONFIGURED)
            return

        row = record.rows[int(str(payload["number"])) - 1]
        added = await self._add(sent, record, row, self.library)
        if added is None:
            return

        now = self.clock.now()
        async with self.viewing() as tx:
            await tx.viewing.add_view(
                View(
                    id=view_id,
                    user_id=UserId.parse(str(payload["user_id"])),
                    title=added.title,
                    quality=_quality(row),
                    tracker=row.indexer,
                    info_hash=added.info_hash,
                    watched_at=now,
                )
            )
            await tx.commit()
        await self.queue.enqueue(
            *measure_payload(view_id, added.info_hash, row, now),
            unique_key=f"measure:{view_id.hex}:0",
        )
        try:
            await self.media_server.refresh()
        except MediaServerUnavailable:
            await self._say(sent, replies.added_without_refresh(added.title))
            return
        await self._say(sent, replies.added(added.title))

    async def _say(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(sent, MessageEdit(text=text))

    async def _add(
        self,
        sent: SentMessage,
        record: SearchRecord,
        row: SearchRow,
        library: StrmLibrary,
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
            names, year = await self._names(record, row)
            title = build_title(
                StreamRow(
                    title=row.title,
                    year=str(year or ""),
                    res=parse_release(row.title).res,
                    source=parse_release(row.title).source,
                    ua_audio=row.ua,
                ),
                names,
                row.hdr,
            )
            existing = present.get(info_hash)
            if existing == CHECK_TITLE:
                # Лишок перевірки: повторне додавання не змінило б назву.
                await self.streamer.remove(info_hash)
            if existing is None or existing == CHECK_TITLE:
                ours = info_hash
            await self.streamer.add(source, title, ADD_SECONDS, keep=True)
            entries = await self._entries(info_hash, record, row, names, year)
            await self.streamer.preload(info_hash, entries[0].file_id)
            await library.write(
                [
                    (e.path, stream_line(self.stream_base, info_hash, e.file_id))
                    for e in entries
                ]
            )
            written = True
            result = _Added(info_hash=info_hash, title=title)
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
            await self._say(sent, replies.failed(reason, left_behind=left_behind))
        return result

    async def _entries(
        self,
        info_hash: str,
        record: SearchRecord,
        row: SearchRow,
        names: WorkNames,
        year: int | None,
    ) -> tuple[StrmEntry, ...]:
        files = await self.streamer.files(info_hash, FILES_LIMIT.total_seconds())
        if not files:
            raise _Failed(replies.NO_FILES)
        name = library_name(names, row.title)
        series = (record.match is not None and record.match.kind == "tv") or _is_series(
            row.title
        )
        if series:
            entries = series_entries(name, year, files, row.title)
        else:
            entries = movie_entries(name, year, files)
        if not entries:
            raise _Failed(replies.NO_EPISODES if series else replies.NO_VIDEO)
        return entries

    async def _names(
        self, record: SearchRecord, row: SearchRow
    ) -> tuple[WorkNames, int | None]:
        """Назви двома мовами й рік.

        TMDB знайшов твір за запитом, а не за обраною роздачею: якщо тип чи рік фільму
        не збігаються, назву й рік беремо з роздачі, щоб вона не лягла в чужу теку.
        """
        match = record.match
        released = release_year(row.title)
        if match is not None and not (match.kind == "movie" and _is_series(row.title)):
            try:
                work = await self.catalog.details(match)
            except CatalogUnavailable:
                # Мова назви з пошуку: протилежна до мови запиту.
                if other_language(match.title) == "en-US":
                    work = WorkDetails(ua=match.title)
                else:
                    work = WorkDetails(en=match.title)
            other_film = (
                match.kind == "movie"
                and released is not None
                and work.year is not None
                and abs(released - work.year) > 1
            )
            if not other_film and (work.ua or work.en):
                return WorkNames(work.ua, work.en), work.year or released
        return WorkNames(en=library_name(WorkNames(), row.title)), released


def _is_series(release_title: str) -> bool:
    return (
        SEASON.search(release_title) is not None
        or title_episodes(release_title) is not None
    )


def _quality(row: SearchRow) -> str:
    named = parse_release(row.title, row.indexer)
    return search_replies.quality(row.res, row.hdr, named.source)
