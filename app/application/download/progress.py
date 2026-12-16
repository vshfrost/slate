"""`/downloads`: список скачувань, що сам оновлюється."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import Messenger
from application.ports.torrents import Downloads

REFRESH_JOB = "downloads_refresh"


@dataclass(frozen=True, kw_only=True)
class DownloadsList:
    downloads: Downloads
    messenger: Messenger
    queue: JobQueue
    clock: Clock

    async def show(self) -> None:
        return None

    async def refresh(self, payload: Mapping[str, JsonValue]) -> None:
        return None
