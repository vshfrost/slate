"""Задачі перевірки файлу роздачі."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.messenger import Messenger
from application.ports.probe import FileProbe
from application.ports.searches import SearchUnitOfWork
from application.ports.torrents import TorrentStreamer
from application.search.owned import OwnedLookup
from domain.releases.chain_profile import ChainConfig

CHECK_JOB = "check"
AUTO_CHECK_JOB = "auto_check"
CHECK_TITLE = "slate-check"


@dataclass(frozen=True, kw_only=True)
class CheckFile:
    streamer: TorrentStreamer
    probe: FileProbe
    owned: OwnedLookup
    clock: Clock
    chain: ChainConfig


@dataclass(frozen=True, kw_only=True)
class _CheckJob:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    check_file: CheckFile
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None


class RunCheck(_CheckJob):
    pass


class AutoCheck(_CheckJob):
    pass
