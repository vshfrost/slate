"""Прибирання роздачі з борди: стрім, скачане з файлами чи лише торент.

Ті самі правила, що в `/now` ([now.md](../../../docs/now.md)): стрім і файли прибирає worker (теки бачить лише він),
«лише торент» виконується одразу. Роздачу називає hash, а не місце в списку: список міг змінитися.
Прибрані роздачі лишаються в журналі, тож тайтл і історія лишаються на стіні.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from application.download.remove import DOWNLOAD_REMOVE_JOB, mark_files
from application.now.remove import STREAM_REMOVE_JOB
from application.ports.job_queue import JobQueue
from application.ports.torrents import (
    Downloads,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.viewing import ViewingUnitOfWork
from domain.releases.ownership import CHECK_TITLE, DOWNLOAD_CATEGORY
from domain.shared.errors import Conflict, NotFound

RemoveMode = Literal["stream", "files", "torrent"]
Outcome = Literal["queued", "removed"]

GONE = "Роздачі вже нема"


class SourceUnavailable(Conflict):
    """Джерело не відповіло: нічого не чіпали."""

    code = "source_unavailable"


@dataclass(frozen=True, kw_only=True)
class RemoveRelease:
    streamer: TorrentStreamer
    downloads: Downloads
    queue: JobQueue
    viewing: Callable[[], ViewingUnitOfWork]

    async def execute(self, info_hash: str, mode: RemoveMode) -> Outcome:
        wanted = info_hash.lower()
        try:
            if mode == "stream":
                return await self._stream(wanted)
            return await self._download(wanted, mode)
        except TorrentsUnavailable as error:
            raise SourceUnavailable(str(error)) from None

    async def _stream(self, info_hash: str) -> Outcome:
        listed = {h.lower(): t for h, t in (await self.streamer.listed()).items()}
        if info_hash not in listed or listed[info_hash] == CHECK_TITLE:
            raise NotFound(GONE)
        await self.queue.enqueue(STREAM_REMOVE_JOB, {"h": info_hash})
        return "queued"

    async def _download(self, info_hash: str, mode: RemoveMode) -> Outcome:
        # Категорію перевіряємо тут і ще раз у задачі: чужий торент не чіпаємо.
        torrent = next(
            (
                t
                for t in await self.downloads.torrents()
                if t.info_hash.lower() == info_hash and t.category == DOWNLOAD_CATEGORY
            ),
            None,
        )
        if torrent is None:
            raise NotFound(GONE)
        if mode == "files":
            await self.queue.enqueue(DOWNLOAD_REMOVE_JOB, {"h": torrent.info_hash})
            return "queued"
        await self.downloads.remove(torrent.info_hash, with_files=False)
        if torrent.progress >= 1:  # скачане лишається в Jellyfin: тайтл «доступний»
            await mark_files(
                self.viewing, torrent.info_hash, kept=True, path=torrent.content_path
            )
        return "removed"
