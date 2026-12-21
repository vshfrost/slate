"""Задача «⬇️ Скачати»: перевірка місця → qBittorrent → історія."""

from collections.abc import Awaitable, Callable, Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
from dataclasses import dataclass, field
from uuid import UUID

from application.download import replies
from application.download.watch import CHECK_EVERY, ready_payload
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import TitleCatalog, TitleMatch
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.searches import (
    SEARCH_TTL,
    SearchRecord,
    SearchRow,
    SearchUnitOfWork,
)
from application.ports.torrents import (
    Downloads,
    DownloadTorrent,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.viewing import View, ViewingUnitOfWork
from application.remux.run import AutoRemux
from application.search import replies as search_replies
from application.stream.naming import (
    history_quality,
    is_series,
    release_names,
    release_title,
)
from domain.identity.ids import UserId
from domain.releases.ownership import DOWNLOAD_CATEGORY

DOWNLOAD_JOB = "download"
# Підтеки теки скачувань: на них дивляться бібліотеки Jellyfin (`slate setup jellyfin`).
MOVIES_FOLDER = "movies"
SHOWS_FOLDER = "shows"
LOAD_SECONDS = 10.0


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
    limit_bytes: int
    remux: AutoRemux | None = None  # без теки скачувань авторемуксу нема
    # Прибирає запис листа очікування, коли роздачу додано.
    fulfilled: Callable[[Mapping[str, JsonValue]], Awaitable[None]] | None = None
    # Перевірка місця й додавання — по одному: інакше двоє разом перевищили б ліміт.
    turn: AbstractAsyncContextManager[object] = field(default_factory=nullcontext)

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повторне виконання (після збою) не додає вдруге й не дублює історію."""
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
        row = record.rows[int(str(payload["number"])) - 1]

        # Замок тримаємо й на записі історії: з неї беруться розміри magnet без метаданих.
        async with self.turn:
            added = await self._add(sent, record, row, view_id, payload)
        if added is None:
            return
        title, already = added
        if self.fulfilled is not None:
            await self.fulfilled(payload)
        reply = replies.already if already else replies.added
        await self._say(sent, reply(title))

    async def _add(
        self,
        sent: SentMessage,
        record: SearchRecord,
        row: SearchRow,
        view_id: UUID,
        payload: Mapping[str, JsonValue],
    ) -> tuple[str, bool] | None:
        """Торент у qBittorrent і запис в історії: назва й чи він уже був; `None` — відмова."""
        try:
            source = await self.streamer.load(row.link, LOAD_SECONDS)
            torrents = await self.downloads.torrents()
            present = next(
                (t for t in torrents if t.info_hash == source.info_hash), None
            )
            if present is not None and present.category != DOWNLOAD_CATEGORY:
                await self._say(sent, replies.FOREIGN)
                return None
            names, year = await release_names(self.catalog, record, row)
            title = release_title(row, names, year)
            if present is None:
                refusal = await self._refusal(row.size, torrents)
                if refusal:
                    await self._say(sent, refusal)
                    return None
                # До додавання: після збою повтор побачить торент, а очікування вже є.
                await self.queue.enqueue(
                    *ready_payload(
                        source.info_hash, view_id.hex, title, str(payload["user_id"])
                    ),
                    unique_key=f"ready:{view_id.hex}:0",
                    run_at=self.clock.now() + CHECK_EVERY,
                )
                if self.remux is not None:
                    await self.remux.expect(source.info_hash)
                await self.downloads.add(
                    source, title, DOWNLOAD_CATEGORY, download_folder(record.match)
                )
        except TorrentsUnavailable as error:
            await self._say(sent, replies.failed(str(error)))
            return None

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
        if used + size > self.limit_bytes:
            return replies.over_limit(self.limit_bytes, used, size)
        free = await self.downloads.free_space()
        needed = size + sum(t.amount_left for t in torrents) + sum(stored.values())
        if free is not None and needed > free:
            return replies.no_space(free, needed)
        return ""

    async def _say(self, sent: SentMessage, text: str) -> None:
        await self.messenger.edit(sent, MessageEdit(text=text))
