"""Авторемукс скачаного: задача аналізу → ffmpeg → атомарна заміна файлу."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer
from application.ports.messenger import Messenger
from application.ports.probe import FileProbe
from application.ports.remux import MediaFiles, RemuxUnitOfWork
from application.ports.torrents import Downloads

REMUX_JOB = "remux"


@dataclass(frozen=True, kw_only=True)
class AutoRemux:
    remuxes: Callable[[], RemuxUnitOfWork]
    downloads: Downloads
    files: MediaFiles
    probe: FileProbe
    media_server: MediaServer
    messenger: Messenger
    queue: JobQueue
    clock: Clock
    dv_convert: bool = False

    async def expect(self, info_hash: str) -> None:
        """Скачування почалось: після 100% буде аналіз."""

    async def request(self, info_hash: str, view_id: str, title: str) -> None:
        """Докачалось: ставить задачу аналізу."""

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None
