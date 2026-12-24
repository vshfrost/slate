"""Задача «⬇️ Скачати»: звірка файлів → перевірка місця → qBittorrent → історія."""

from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field, replace
from datetime import timedelta
from uuid import UUID

from application.download import replies
from application.download.watch import CHECK_EVERY, ready_payload
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import TitleCatalog, TitleMatch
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
    Downloads,
    DownloadTorrent,
    TorrentSource,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.viewing import View, ViewingUnitOfWork
from application.remux.run import AutoRemux
from application.search import replies as search_replies
from application.settings.profile import CurrentProfile
from application.stream import replies as stream_replies
from application.stream.naming import (
    files_refusal,
    history_quality,
    is_series,
    named_by_files,
    release_facts,
    release_names,
    release_title,
    release_work,
    verify_files,
)
from application.temporary_torrents import TemporaryTorrents
from application.works.link import LinkWork
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.library import feature_files
from domain.releases.ownership import DOWNLOAD_CATEGORY

DOWNLOAD_JOB = "download"
# Підтеки теки скачувань: на них дивляться бібліотеки Jellyfin (`slate setup jellyfin`).
MOVIES_FOLDER = "movies"
SHOWS_FOLDER = "shows"
LOAD_SECONDS = 10.0
FILES_SECONDS = 60.0


def download_folder(match: TitleMatch | None) -> str:
    """Серіал TMDB — `shows`; фільм і невідомий твір — `movies`."""
    return SHOWS_FOLDER if _is_tv(match) else MOVIES_FOLDER


def _is_tv(match: TitleMatch | None) -> bool:
    return match is not None and match.kind == "tv"


@dataclass(frozen=True, kw_only=True)
class DownloadRelease:
    searches: Callable[[], SearchUnitOfWork]
    viewing: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    catalog: TitleCatalog
    streamer: TorrentStreamer
    downloads: Downloads
    profile: CurrentProfile
    temporary: TemporaryTorrents = field(default_factory=TemporaryTorrents)
    remux: AutoRemux | None = None  # без теки скачувань авторемуксу нема
    check_every: timedelta = CHECK_EVERY  # через скільки перша перевірка скачування
    # Прибирає запис листа очікування, коли роздачу додано.
    fulfilled: Callable[[Mapping[str, JsonValue]], Awaitable[None]] | None = None
    works: LinkWork | None = None  # без нього додавання не звʼязується з твором
    # Перевірка місця й додавання — по одному: інакше двоє разом перевищили б ліміт.
    turn: AbstractAsyncContextManager[object] = field(default_factory=nullcontext)

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повторне виконання (після збою) не додає вдруге й не дублює історію."""
        sent = SentMessage(str(payload["message_id"]))
        async with self.searches() as tx:
            record = await tx.searches.get(UUID(str(payload["search_id"])))
        if record is None or self.clock.now() - record.created_at >= SEARCH_TTL:
            expired = search_replies.search_expired()
            await self.messenger.edit(
                sent, MessageEdit(title=expired.title, text=expired.text)
            )
            return
        row = record.rows[int(str(payload["number"])) - 1]

        # Звірка чекає метаданих до хвилини, тож іде до замка.
        checked = await self._verify(sent, record, row)
        if checked is None:
            return

        # Замок тримаємо й на записі історії: з неї беруться розміри magnet без метаданих.
        async with self.turn:
            added = await self._add(sent, record, checked, payload)
        if added is None:
            return
        title, already = added
        if self.fulfilled is not None:
            await self.fulfilled(payload)
        reply = replies.already if already else replies.added
        await self._say(sent, reply(title))

    async def _verify(
        self, sent: SentMessage, record: SearchRecord, row: SearchRow
    ) -> tuple[TorrentSource, SearchRow] | None:
        """Роздача й рядок, з якого будувати назву; `None` — відмова.

        Торент, що вже є в qBittorrent, додано раніше: його файли не звіряються.
        """
        try:
            source = await self.streamer.load(row.link, LOAD_SECONDS)
            for torrent in await self.downloads.torrents():
                if torrent.info_hash == source.info_hash:
                    # Під назвою з роздачі його вже додавали: лишаємо її.
                    named = replace(row, doubt=True)
                    names, year = await release_names(self.catalog, record, named)
                    same = torrent.name == release_title(named, names, year)
                    return source, named if same else row
            files = await self.temporary.files(self.streamer, source, FILES_SECONDS)
        except TorrentsUnavailable as error:
            await self._fail(sent, replies.failed(str(error)))
            return None
        if not files:
            await self._fail(sent, replies.failed(stream_replies.NO_FILES))
            return None
        verdict = await verify_files(
            self.catalog,
            record,
            row,
            [f.path for f in feature_files(files)],
            self.clock.now().year,
        )
        if refusal := files_refusal(verdict):
            await self._fail(sent, replies.failed(refusal))
            return None
        return source, named_by_files(row, verdict)

    async def _add(
        self,
        sent: SentMessage,
        record: SearchRecord,
        checked: tuple[TorrentSource, SearchRow],
        payload: Mapping[str, JsonValue],
    ) -> tuple[str, bool] | None:
        """Торент у qBittorrent і запис в історії: назва й чи він уже був; `None` — відмова."""
        source, row = checked
        view_id = UUID(str(payload["view_id"]))
        try:
            torrents = await self.downloads.torrents()
            present = next(
                (t for t in torrents if t.info_hash == source.info_hash), None
            )
            if present is not None and present.category != DOWNLOAD_CATEGORY:
                await self._fail(sent, replies.FOREIGN)
                return None
            resolved = await release_work(self.catalog, record, row)
            title = release_title(row, resolved.names, resolved.year)
            if present is None:
                refusal = await self._refusal(row.size, torrents)
                if refusal:
                    await self._fail(sent, refusal)
                    return None
                # До додавання: після збою повтор побачить торент, а очікування вже є.
                await self.queue.enqueue(
                    *ready_payload(
                        source.info_hash,
                        view_id.hex,
                        title,
                        str(payload["user_id"]),
                        Channel.parse(payload.get("channel")),
                    ),
                    unique_key=f"ready:{view_id.hex}:0",
                    run_at=self.clock.now() + self.check_every,
                )
                if self.remux is not None:
                    await self.remux.expect(source.info_hash)
                await self.downloads.add(
                    source, title, DOWNLOAD_CATEGORY, download_folder(record.match)
                )
        except TorrentsUnavailable as error:
            await self._fail(sent, replies.failed(str(error)))
            return None

        work_id = (
            None if self.works is None else await self.works.execute(resolved.work)
        )
        async with self.viewing() as tx:
            await tx.viewing.add_view(
                View(
                    id=view_id,
                    user_id=UserId.parse(str(payload["user_id"])),
                    title=title,
                    quality=history_quality(row),
                    tracker=row.indexer,
                    info_hash=source.info_hash,
                    watched_at=self.clock.now(),
                    downloaded=True,
                    size=row.size,
                    series=_is_tv(record.match) or is_series(row.title),
                    work_id=work_id,
                    channel=Channel.parse(payload.get("channel")),
                    **release_facts(row),
                )
            )
            await tx.commit()
        return title, present is not None

    async def _refusal(self, size: int, torrents: list[DownloadTorrent]) -> str:
        """Чому роздача не вміститься; порожньо — вміститься."""
        if size <= 0:
            return replies.UNKNOWN_SIZE
        ours = [t for t in torrents if t.category == DOWNLOAD_CATEGORY]
        async with self.viewing() as tx:
            # Magnet без метаданих qBittorrent рахує за 0: беремо розмір з історії.
            stored = await tx.viewing.downloaded_sizes(
                [t.info_hash for t in ours if t.size <= 0]
            )
        used = sum(t.size for t in ours) + sum(stored.values())
        limit = (await self.profile.current()).limit_bytes
        if used + size > limit:
            return replies.over_limit(limit, used, size)
        free = await self.downloads.free_space()
        needed = size + sum(t.amount_left for t in torrents) + sum(stored.values())
        if free is not None and needed > free:
            return replies.no_space(free, needed)
        return ""

    async def _say(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(sent, MessageEdit(text=text))

    async def _fail(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(
            sent, MessageEdit(text=text, notice=NoticeKind.ADD_FAILED)
        )
