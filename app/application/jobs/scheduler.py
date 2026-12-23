"""Періодичні задачі: слот cron ставить у чергу рівно одну задачу, хоч скільки воркерів."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, tzinfo
from typing import Protocol

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from domain.jobs.cron import CronSchedule


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleEntry:
    name: str
    cron: CronSchedule
    kind: str
    payload: Mapping[str, JsonValue]
    # Слоти до цього моменту не наздоганяють: розклад змінили вже після них.
    since: datetime | None = None


class Ticker(Protocol):
    async def tick(self) -> int: ...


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
        now = self._clock.now()
        queued = 0
        for entry in self._entries:
            slot = entry.cron.latest_slot(now, self._zone)
            if now - slot > self._grace:
                continue
            # Розклад змінили вже після цього слота: його час уже не чинний або вже відпрацьований.
            if entry.since is not None and slot < entry.since:
                continue
            # Ключ слота зайнятий — слот уже поставив цей або інший воркер.
            job_id = await self._queue.enqueue(
                entry.kind,
                entry.payload,
                unique_key=f"schedule:{entry.name}:{slot.isoformat()}",
            )
            queued += job_id is not None
        return queued
