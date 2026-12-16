"""Воркер задач. Запуск: `python -m bootstrap.worker`.

Бере задачі з черги й виконує їх обробниками, ставить задачі за розкладом. Конкретні задачі
реєструються в `job_handlers` і `SCHEDULE`.
"""

import asyncio
import logging
import signal
import socket
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import timedelta
from os import getpid
from zoneinfo import ZoneInfo

from application.download.add import DOWNLOAD_JOB
from application.download.progress import REFRESH_JOB
from application.download.watch import READY_JOB
from application.jobs.processor import JobHandler, JobProcessor
from application.jobs.scheduler import ScheduleEntry, Scheduler
from application.now.remove import STREAM_REMOVE_JOB
from application.remux.run import REMUX_JOB
from application.search.check import AUTO_CHECK_JOB, CHECK_JOB
from application.search.start import SEARCH_JOB
from application.stream.measure import MEASURE_JOB
from application.stream.run import STREAM_JOB
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from domain.jobs.retry import RetryPolicy
from infrastructure.jobs.lane import ExclusiveLane
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.jobs.runner import run_lane, run_worker
from infrastructure.jobs.signal import PostgresJobSignal

logger = logging.getLogger(__name__)

# Періодичні задачі: додаються разом з конкретними задачами.
SCHEDULE: Sequence[ScheduleEntry] = ()


def job_handlers(container: Container) -> Mapping[str, JobHandler]:
    """Обробники за видом задачі."""
    remux = container.auto_remux
    return {
        **({REMUX_JOB: remux.execute} if remux else {}),
        SEARCH_JOB: container.run_search.execute,
        CHECK_JOB: container.run_check.execute,
        AUTO_CHECK_JOB: container.auto_check.execute,
        STREAM_JOB: container.stream_release.execute,
        MEASURE_JOB: container.measure_speed.execute,
        DOWNLOAD_JOB: container.download_release.execute,
        READY_JOB: container.watch_download.execute,
        REFRESH_JOB: container.downloads_list.refresh,
        STREAM_REMOVE_JOB: container.remove_stream.execute,
    }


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
        worker_id = f"{socket.gethostname()}:{getpid()}"
        # Ремукс триває довго, тому йде окремою смугою: решта черги його не чекає.
        self._processor = JobProcessor(
            queue=PostgresJobQueue(
                container.engine, container.clock, skip=(REMUX_JOB,)
            ),
            handlers=handlers,
            retry=retry,
            clock=container.clock,
            worker_id=worker_id,
        )
        remux_handlers = {k: v for k, v in handlers.items() if k == REMUX_JOB}
        self._lane = ExclusiveLane(
            container.engine,
            JobProcessor(
                queue=PostgresJobQueue(
                    container.engine, container.clock, only=(REMUX_JOB,)
                ),
                handlers=remux_handlers,
                # Хто тримає замок смуги, той знає: `running` — покинуті.
                retry=replace(retry, abandoned_after=timedelta()),
                clock=container.clock,
                worker_id=worker_id,
            ),
        )
        self._has_lane = bool(remux_handlers)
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
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(
                    run_worker(
                        processor=self._processor,
                        scheduler=self._scheduler,
                        signal=PostgresJobSignal(self._container.engine),
                        poll_interval=self._poll_interval,
                        stop=stop,
                    )
                )
                if self._has_lane:
                    tasks.create_task(
                        run_lane(
                            lane=self._lane,
                            poll_interval=self._poll_interval,
                            stop=stop,
                        )
                    )
        finally:
            await self._container.engine.dispose()


def build_worker(
    settings: Settings, handlers: Mapping[str, JobHandler] | None = None
) -> Worker:
    container = build_container(settings)
    return Worker(container, job_handlers(container) if handlers is None else handlers)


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
