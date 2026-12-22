"""Задача, що чекає кінця скачування й каже про це в чат."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta

from application.download import replies
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, MediaServerUnavailable
from application.ports.messenger import Messenger
from application.ports.torrents import Downloads, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork
from application.remux.run import AutoRemux
from domain.identity.ids import UserId
from domain.releases.ownership import DOWNLOAD_CATEGORY

READY_JOB = "download_ready"
CHECK_EVERY = timedelta(seconds=30)


def ready_payload(
    info_hash: str, view_id: str, title: str, user_id: str | None = None
) -> tuple[str, dict[str, JsonValue]]:
    """Вид і дані першої задачі очікування."""
    return READY_JOB, {
        "info_hash": info_hash,
        "view_id": view_id,
        "title": title,
        "step": 0,
        "user_id": user_id,
    }


@dataclass(frozen=True, kw_only=True)
class WatchDownload:
    downloads: Downloads
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    media_server: MediaServer
    viewing: Callable[[], ViewingUnitOfWork] | None = None
    remux: AutoRemux | None = None

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Прибраний торент більше не чекають."""
        try:
            torrents = await self.downloads.torrents()
        except TorrentsUnavailable:
            await self._again(payload)
            return
        torrent = next(
            (
                t
                for t in torrents
                if t.info_hash == payload["info_hash"]
                and t.category == DOWNLOAD_CATEGORY
            ),
            None,
        )
        if torrent is None:
            return
        if torrent.progress < 1:
            await self._again(payload)
            return
        if self.remux is not None:
            await self.remux.request(
                torrent.info_hash,
                str(payload["view_id"]),
                str(payload["title"]),
                payload.get("user_id"),
            )
        try:
            await self.media_server.refresh()
            refreshed = True
        except MediaServerUnavailable:
            refreshed = False
        # Задача, поставлена до появи авторів, його не має.
        author = payload.get("user_id")
        await self.messenger.send(
            replies.ready(
                str(payload["title"]),
                refreshed=refreshed,
                mention=None if author is None else UserId.parse(str(author)),
            )
        )

    async def _again(self, payload: Mapping[str, JsonValue]) -> None:
        step = int(str(payload["step"])) + 1
        await self.queue.enqueue(
            READY_JOB,
            {**payload, "step": step},
            unique_key=f"ready:{payload['view_id']}:{step}",
            run_at=self.clock.now() + CHECK_EVERY,
        )
