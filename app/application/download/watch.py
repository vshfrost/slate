"""Задача, що чекає кінця скачування й каже про це в чат."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer
from application.ports.messenger import Messenger
from application.ports.torrents import Downloads

READY_JOB = "download_ready"


@dataclass(frozen=True, kw_only=True)
class WatchDownload:
    downloads: Downloads
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    media_server: MediaServer

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None


def ready_payload(
    info_hash: str, view_id: str, title: str
) -> tuple[str, dict[str, JsonValue]]:
    """Вид і дані першої задачі очікування."""
    return READY_JOB, {
        "info_hash": info_hash,
        "view_id": view_id,
        "title": title,
        "step": 0,
    }
