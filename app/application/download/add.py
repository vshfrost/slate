"""Задача «⬇️ Скачати»: перевірка місця → qBittorrent → історія."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import TitleCatalog
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork
from application.ports.torrents import Downloads, TorrentStreamer
from application.ports.viewing import ViewingUnitOfWork

DOWNLOAD_JOB = "download"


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

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None
