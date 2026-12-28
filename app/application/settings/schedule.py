"""Розклад листа очікування й серіалів за налаштуваннями з бази: читається щоразу, без перезапуску."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from application.jobs.scheduler import ScheduleEntry, Scheduler
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.series.check import SERIES_SCAN_JOB
from application.settings.desk import AppSettings, CurrentSettings
from application.waitlist.check import WAIT_SCAN_JOB
from domain.jobs.cron import daily


def entries(current: AppSettings) -> tuple[ScheduleEntry, ...]:
    return (
        *(
            ScheduleEntry(
                name=f"waitlist:{at:%H:%M}",
                cron=cron,
                kind=WAIT_SCAN_JOB,
                payload={},
                since=current.wait_since,
            )
            for at, cron in zip(
                current.wait_times, daily(current.wait_times), strict=True
            )
        ),
        *(
            ScheduleEntry(
                name=f"series:{at:%H:%M}",
                cron=cron,
                kind=SERIES_SCAN_JOB,
                payload={},
                since=current.series_since,
            )
            for at, cron in zip(
                current.series_times, daily(current.series_times), strict=True
            )
        ),
    )


@dataclass(frozen=True, kw_only=True)
class ConfiguredScheduler:
    settings: CurrentSettings
    queue: JobQueue
    clock: Clock
    grace: timedelta
    extra: Sequence[ScheduleEntry] = ()  # записи, що не залежать від налаштувань

    async def tick(self) -> int:
        """Ставить задачі за чинними налаштуваннями; повертає, скільки поставлено саме цим викликом."""
        current = await self.settings.current()
        scheduler = Scheduler(
            queue=self.queue,
            clock=self.clock,
            zone=ZoneInfo(current.timezone),
            entries=(*entries(current), *self.extra),
            grace=self.grace,
        )
        return await scheduler.tick()
