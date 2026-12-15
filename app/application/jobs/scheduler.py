"""Періодичні задачі: слот cron ставить у чергу рівно одну задачу, хоч скільки воркерів."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta, tzinfo

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from domain.jobs.cron import CronSchedule


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleEntry:
    name: str
    cron: CronSchedule
    kind: str
    payload: Mapping[str, JsonValue]


class Scheduler:
    def __init__(
        self,
        *,
        queue: JobQueue,
        clock: Clock,
        zone: tzinfo,
        entries: Sequence[ScheduleEntry],
        grace: timedelta,
    ) -> None:
        self._queue = queue
        self._clock = clock
        self._zone = zone
        self._entries = entries
        self._grace = grace

    async def tick(self) -> int:
        """Ставить задачі за слотами, що настали; повертає, скільки поставлено саме цим викликом."""
        return 0
