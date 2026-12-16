"""Задача заміру швидкості рою після додавання на стрім."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.torrents import TorrentStreamer
from application.ports.viewing import ViewingUnitOfWork

MEASURE_JOB = "measure"


@dataclass(frozen=True, kw_only=True)
class MeasureSpeed:
    uow: Callable[[], ViewingUnitOfWork]
    queue: JobQueue
    clock: Clock
    streamer: TorrentStreamer

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None
