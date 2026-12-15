"""Воркер задач. Запуск: `python -m bootstrap.worker`.

Бере задачі з черги й виконує їх обробниками, ставить задачі за розкладом. Конкретні задачі
реєструються в `HANDLERS` і `SCHEDULE`.
"""

import asyncio
import logging
import signal
import socket
from collections.abc import Mapping, Sequence
from datetime import timedelta
from os import getpid
from zoneinfo import ZoneInfo

from application.jobs.processor import JobHandler, JobProcessor
from application.jobs.scheduler import ScheduleEntry, Scheduler
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from domain.jobs.retry import RetryPolicy
from infrastructure.jobs.runner import run_worker
from infrastructure.jobs.signal import PostgresJobSignal

logger = logging.getLogger(__name__)

# Обробники за видом задачі й періодичні задачі: додаються разом з конкретними задачами.
HANDLERS: Mapping[str, JobHandler] = {}
SCHEDULE: Sequence[ScheduleEntry] = ()


class Worker:
    def __init__(
        self, container: Container, handlers: Mapping[str, JobHandler]
    ) -> None:
        settings = container.settings
        self._container = container
        self._poll_interval = timedelta(seconds=settings.worker_poll_seconds)
        retry = RetryPolicy(
            max_attempts=settings.job_max_attempts,
            base_delay=timedelta(seconds=settings.job_retry_base_seconds),
            max_delay=timedelta(seconds=settings.job_retry_max_seconds),
            abandoned_after=timedelta(seconds=settings.job_abandoned_after_seconds),
        )
        self._processor = JobProcessor(
            queue=container.job_queue,
            handlers=handlers,
            retry=retry,
            clock=container.clock,
            worker_id=f"{socket.gethostname()}:{getpid()}",
        )
        self._scheduler = Scheduler(
            queue=container.job_queue,
            clock=container.clock,
            zone=ZoneInfo(settings.timezone),
            entries=SCHEDULE,
            grace=timedelta(seconds=settings.schedule_grace_seconds),
        )

    async def run(self, stop: asyncio.Event) -> None:
        """Працює до `stop`, потім закриває пул з'єднань."""
        try:
            await run_worker(
                processor=self._processor,
                scheduler=self._scheduler,
                signal=PostgresJobSignal(self._container.engine),
                poll_interval=self._poll_interval,
                stop=stop,
            )
        finally:
            await self._container.engine.dispose()


def build_worker(
    settings: Settings, handlers: Mapping[str, JobHandler] | None = None
) -> Worker:
    return Worker(build_container(settings), HANDLERS if handlers is None else handlers)


async def _serve(worker: Worker) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(number, stop.set)
    await worker.run(stop)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s"
    )
    asyncio.run(_serve(build_worker(Settings())))


if __name__ == "__main__":
    main()
