"""Планова перевірка: задача на кожен серіал, заміна роздачі, мертві роздачі."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import tzinfo

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, StrmLibrary
from application.ports.messenger import Messenger
from application.ports.series import SeriesUnitOfWork
from application.ports.torrents import TorrentStreamer
from domain.jobs.cron import CronSchedule

SERIES_SCAN_JOB = "series_scan"
SERIES_CHECK_JOB = "series_check"
SERIES_NOTIFY_JOB = "series_notify"


@dataclass(frozen=True, kw_only=True)
class ScanSeries:
    uow: Callable[[], SeriesUnitOfWork]
    queue: JobQueue
    clock: Clock
    crons: Sequence[CronSchedule]
    zone: tzinfo

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None


@dataclass(frozen=True, kw_only=True)
class CheckSeries:
    uow: Callable[[], SeriesUnitOfWork]
    queue: JobQueue
    clock: Clock
    streamer: TorrentStreamer
    library: StrmLibrary | None
    stream_base: str
    media_server: MediaServer
    messenger: Messenger

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None

    async def notify(self, payload: Mapping[str, JsonValue]) -> None:
        return None
