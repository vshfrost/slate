"""Прибирання роздачі з борди: стрім, скачане з файлами чи лише торент."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from application.ports.job_queue import JobQueue
from application.ports.torrents import Downloads, TorrentStreamer
from application.ports.viewing import ViewingUnitOfWork

RemoveMode = Literal["stream", "files", "torrent"]
Outcome = Literal["queued", "removed"]


@dataclass(frozen=True, kw_only=True)
class RemoveRelease:
    streamer: TorrentStreamer
    downloads: Downloads
    queue: JobQueue
    viewing: Callable[[], ViewingUnitOfWork]

    async def execute(self, info_hash: str, mode: RemoveMode) -> Outcome:
        raise NotImplementedError
