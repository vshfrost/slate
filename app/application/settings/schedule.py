"""Розклад листа очікування й серіалів за налаштуваннями з бази: читається щоразу, без перезапуску."""

from dataclasses import dataclass
from datetime import timedelta

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.settings.desk import CurrentSettings


@dataclass(frozen=True, kw_only=True)
class ConfiguredScheduler:
    settings: CurrentSettings
    queue: JobQueue
    clock: Clock
    grace: timedelta

    async def tick(self) -> int:
        raise NotImplementedError
