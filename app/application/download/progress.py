"""`/downloads`: список скачувань, що сам оновлюється."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta

from application.chat.commands import FIND_BUTTON
from application.download import replies
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    OutgoingMessage,
    SentMessage,
)
from application.ports.remux import RemuxUnitOfWork
from application.ports.torrents import Downloads, DownloadTorrent, TorrentsUnavailable
from application.remux import replies as remux_replies
from domain.releases.ownership import DOWNLOAD_CATEGORY
from domain.releases.remux import RemuxState

REFRESH_JOB = "downloads_refresh"
REFRESH_EVERY = timedelta(seconds=10)  # не частіше
_BUSY = (RemuxState.WAITING, RemuxState.ANALYZING, RemuxState.REMUXING)


async def own_downloads(downloads: Downloads) -> list[DownloadTorrent]:
    """Скачування slate: спершу ті, що качаються."""
    return sorted(
        (t for t in await downloads.torrents() if t.category == DOWNLOAD_CATEGORY),
        key=lambda t: (t.progress >= 1, t.name, t.info_hash),
    )


async def from_start(downloads: Downloads, torrent: DownloadTorrent) -> int | None:
    """«Готово з початку» для рядка; у скачаного його нема."""
    if torrent.progress >= 1:
        return None
    return await downloads.ready_from_start(torrent.info_hash)


async def remux_progress(
    remuxes: Callable[[], RemuxUnitOfWork] | None, torrents: list[DownloadTorrent]
) -> tuple[dict[str, str], bool]:
    """Стан авторемуксу скачаних для рядків і чи хоч один ще триває."""
    if remuxes is None or not torrents:
        return {}, False
    async with remuxes() as tx:
        found = await tx.remuxes.of([t.info_hash for t in torrents])
    finished = {
        t.info_hash: found[t.info_hash]
        for t in torrents
        if t.progress >= 1 and t.info_hash in found
    }
    steps = {
        info_hash: remux_replies.step(remux, downloaded=True)
        for info_hash, remux in finished.items()
    }
    return steps, any(remux.state in _BUSY for remux in finished.values())


@dataclass(frozen=True, kw_only=True)
class DownloadsList:
    downloads: Downloads
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    remuxes: Callable[[], RemuxUnitOfWork] | None = None

    async def show(self) -> None:
        try:
            message, active = await self._render()
        except TorrentsUnavailable:
            await self.messenger.send(
                replace(
                    replies.message(replies.UNAVAILABLE), keyboard_button=FIND_BUTTON
                )
            )
            return
        sent = await self.messenger.send(message)
        if active:
            await self._schedule(sent.id, 1, message.text)

    async def refresh(self, payload: Mapping[str, JsonValue]) -> None:
        """Править те саме повідомлення; без змін у тексті не чіпає його."""
        message_id, shown = str(payload["message_id"]), str(payload["shown"])
        step = int(str(payload["step"])) + 1
        try:
            message, active = await self._render()
        except TorrentsUnavailable:
            await self._schedule(message_id, step, shown)
            return
        if message.text != shown:
            await self.messenger.edit(
                SentMessage(message_id),
                MessageEdit(text=message.text, buttons=message.buttons or None),
            )
        if active:
            await self._schedule(message_id, step, message.text)

    async def _render(self) -> tuple[OutgoingMessage, bool]:
        """Повідомлення зі списком і чи щось ще качається."""
        ours = await own_downloads(self.downloads)
        rows = [(t, await from_start(self.downloads, t)) for t in ours[: replies.SHOWN]]
        rows += [(t, None) for t in ours[replies.SHOWN :]]
        steps, busy = await remux_progress(self.remuxes, ours)
        active = busy or any(t.progress < 1 for t in ours)
        return replies.listing(rows, steps), active

    async def _schedule(self, message_id: str, step: int, shown: str) -> None:
        await self.queue.enqueue(
            REFRESH_JOB,
            {"message_id": message_id, "step": step, "shown": shown},
            unique_key=f"downloads:{message_id}:{step}",
            run_at=self.clock.now() + REFRESH_EVERY,
        )
