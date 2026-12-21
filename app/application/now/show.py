"""`/now`: що зараз на стрімі (TorrServer) й качається (qBittorrent).

Повідомлення оновлюється задачами черги, поки щось качається; оновлюється лише найновіше `/now`.
"""

import hashlib
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.download import replies as download_replies
from application.download.progress import (
    REFRESH_EVERY,
    from_start,
    own_downloads,
    remux_progress,
)
from application.now import replies
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    OutgoingMessage,
    SentMessage,
)
from application.ports.remux import RemuxUnitOfWork
from application.ports.torrents import (
    Downloads,
    DownloadTorrent,
    TorrentStreamer,
    TorrentsUnavailable,
)
from domain.releases.ownership import CHECK_TITLE

NOW_WATCH_JOB = "now_watch"  # перший крок оновлення: ставить кожен `/now`
NOW_REFRESH_JOB = "now_refresh"


@dataclass(frozen=True)
class _Snapshot:
    message: OutgoingMessage
    active: bool  # щось качається чи ремукситься
    downloads_down: bool

    @property
    def digest(self) -> str:
        shown = repr((self.message.text, self.message.buttons))
        return hashlib.sha256(shown.encode()).hexdigest()


@dataclass(frozen=True, kw_only=True)
class NowList:
    streamer: TorrentStreamer
    downloads: Downloads
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    remuxes: Callable[[], RemuxUnitOfWork] | None = None

    async def show(self, page: int = 1) -> None:
        """Нове повідомлення; з цієї миті попередні більше не оновлюються."""
        snapshot = await self._snapshot(page)
        sent = await self.messenger.send(snapshot.message)
        # Ставиться й тоді, коли нічого не качається: задача позначає найновіше `/now`.
        await self._schedule(NOW_WATCH_JOB, sent.id, 1, page, snapshot.digest)

    async def refresh(self, payload: Mapping[str, JsonValue]) -> None:
        """Править те саме повідомлення; без змін не чіпає його."""
        message_id, shown = str(payload["message_id"]), str(payload["shown"])
        step, page = int(str(payload["step"])) + 1, int(str(payload["page"]))
        latest = await self.queue.newest(NOW_WATCH_JOB)
        if latest is None or latest["message_id"] != message_id:
            return
        snapshot = await self._snapshot(page)
        if snapshot.downloads_down:  # старий список кращий за список без скачувань
            await self._schedule(NOW_REFRESH_JOB, message_id, step, page, shown)
            return
        if snapshot.digest != shown:
            await self.messenger.edit(
                SentMessage(message_id),
                MessageEdit(
                    text=snapshot.message.text,
                    # Прибрати кнопки не можна: замість застарілих — «Оновити».
                    buttons=snapshot.message.buttons or replies.reload_buttons(page),
                ),
            )
        if snapshot.active:
            await self._schedule(
                NOW_REFRESH_JOB, message_id, step, page, snapshot.digest
            )

    async def _snapshot(self, page: int) -> _Snapshot:
        """Недоступне джерело не ховає друге: замість його рядків — попередження."""
        streams: list[tuple[str, str]] = []
        downloads: list[DownloadTorrent] = []
        warnings: list[str] = []
        downloads_down = False
        try:
            listed = await self.streamer.listed()
        except TorrentsUnavailable:
            warnings.append(replies.NO_STREAMS)
        else:
            streams = sorted(
                (
                    (info_hash, title or info_hash)
                    for info_hash, title in listed.items()
                    if title != CHECK_TITLE  # тимчасовий торент перевірки
                ),
                key=lambda s: (s[1], s[0]),
            )
        starts: dict[str, int | None] = {}
        try:
            downloads = await own_downloads(self.downloads)
            view = replies.page_of(len(streams) + len(downloads), page)
            first = max(0, view.start - len(streams))
            last = max(0, view.stop - len(streams))
            for torrent in downloads[first:last]:
                starts[torrent.info_hash] = await from_start(self.downloads, torrent)
        except TorrentsUnavailable:
            downloads, downloads_down = [], True
            warnings.append(replies.NO_DOWNLOADS)
        steps, busy = await remux_progress(self.remuxes, downloads)
        active = busy or any(t.progress < 1 for t in downloads)
        lines = [
            (
                t.info_hash,
                download_replies.line(
                    t, starts.get(t.info_hash), steps.get(t.info_hash, "")
                ),
            )
            for t in downloads
        ]
        message = replies.listing(streams, lines, warnings, page=page)
        return _Snapshot(message, active, downloads_down)

    async def _schedule(
        self, kind: str, message_id: str, step: int, page: int, shown: str
    ) -> None:
        await self.queue.enqueue(
            kind,
            {"message_id": message_id, "step": step, "page": page, "shown": shown},
            unique_key=f"now:{message_id}:{step}",
            run_at=self.clock.now() + REFRESH_EVERY,
        )
