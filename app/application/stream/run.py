"""Задача «▶️ Стрім»: торент у TorrServer → `.strm` у бібліотеку Jellyfin → історія."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, StrmLibrary
from application.ports.media import TitleCatalog
from application.ports.messenger import Messenger
from application.ports.searches import SearchUnitOfWork
from application.ports.torrents import TorrentStreamer
from application.ports.viewing import ViewingUnitOfWork

STREAM_JOB = "stream"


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
        return None
