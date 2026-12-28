"""Застарілий серіал: питання «що робити» замість видалення."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.messenger import Messenger
from application.ports.series import SeriesUnitOfWork
from application.ports.torrents import TorrentStreamer

SERIES_ASK_JOB = "series_ask"


@dataclass(frozen=True, kw_only=True)
class StaleQuestion:
    uow: Callable[[], SeriesUnitOfWork]
    messenger: Messenger
    streamer: TorrentStreamer
    clock: Clock

    async def ask(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
