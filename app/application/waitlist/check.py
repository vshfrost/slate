"""Планова перевірка листа очікування: задача на кожен тайтл."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta, tzinfo

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import Messenger
from application.ports.waitlist import WaitlistUnitOfWork
from application.search.check import CheckFile
from application.search.run import RunSearch
from domain.jobs.cron import CronSchedule
from domain.releases.chain_profile import ChainConfig

WAIT_SCAN_JOB = "wait_scan"
WAIT_CHECK_JOB = "wait_check"
WAIT_CRON = CronSchedule.parse("0 9,18 * * *")
SPACING = timedelta(minutes=5)


@dataclass(frozen=True, kw_only=True)
class ScanWaitlist:
    uow: Callable[[], WaitlistUnitOfWork]
    queue: JobQueue
    clock: Clock
    zone: tzinfo

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None


@dataclass(frozen=True, kw_only=True)
class CheckWaiting:
    uow: Callable[[], WaitlistUnitOfWork]
    search: RunSearch
    check_file: CheckFile
    messenger: Messenger
    ids: IdGenerator
    chain: ChainConfig

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        return None
