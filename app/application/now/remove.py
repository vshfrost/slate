"""«🗑» біля стріму: питання в чаті, а прибирання — задачею воркера (теку `.strm` має лише він)."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.now.show import NowList
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, StrmLibrary
from application.ports.messenger import Messenger
from application.ports.torrents import TorrentStreamer
from domain.identity.access import Action

STREAM_REMOVE_JOB = "stream_remove"


@dataclass(frozen=True, kw_only=True)
class NowClicks:
    streamer: TorrentStreamer
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    listing: NowList

    async def execute(self, action: Action, data: Mapping[str, object]) -> bool:
        """Заглушка."""
        return False


@dataclass(frozen=True, kw_only=True)
class RemoveStream:
    streamer: TorrentStreamer
    library: StrmLibrary | None  # None — теку `.strm` не задано
    messenger: Messenger
    media_server: MediaServer

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Заглушка."""
