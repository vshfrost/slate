"""Воркер задач. Запуск: `python -m bootstrap.worker`.

Бере задачі з черги й виконує їх обробниками, ставить задачі за розкладом. Конкретні задачі
реєструються в `job_handlers` і `schedule`.
"""

import asyncio
import logging
import signal
import socket
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from os import getpid
from zoneinfo import ZoneInfo

from application.chat.broadcast import DELIVER_JOB
from application.chat.keyboard_return import KEYBOARD_RETURN_JOB
from application.dots.sync import DOTS_JOB
from application.download.add import DOWNLOAD_JOB
from application.download.remove import DOWNLOAD_REMOVE_JOB
from application.download.watch import READY_JOB
from application.jobs.processor import JobHandler, JobProcessor
from application.jobs.scheduler import ScheduleEntry, Scheduler
from application.library_refresh import LIBRARY_REFRESH_JOB
from application.now.remove import STREAM_REMOVE_JOB
from application.now.show import NOW_REFRESH_JOB, NOW_WATCH_JOB
from application.one_version import ONE_VERSION_JOB
from application.ports.job_queue import JsonValue
from application.remux.run import REMUX_JOB
from application.search.check import (
    SEARCH_CHECK_JOB,
    SEARCH_DELIVER_JOB,
    WAIT_DELIVER_JOB,
)
from application.search.progress import SEARCH_PROGRESS_JOB
from application.search.start import SEARCH_JOB
from application.series.check import (
    SERIES_CHECK_JOB,
    SERIES_NOTIFY_JOB,
    SERIES_SCAN_JOB,
)
from application.series.stale import SERIES_ASK_JOB
from application.settings.schedule import ConfiguredScheduler
from application.stream.jobs import STREAM_CLEANUP_JOB
from application.stream.measure import MEASURE_JOB
from application.stream.run import STREAM_JOB
from application.torrent_file.jobs import (
    TORRENT_FILE_CLEAN_JOB,
    TORRENT_FILE_MEASURE_JOB,
)
from application.waitlist.auto_done import WAIT_VERIFY_JOB
from application.waitlist.check import (
    WAIT_CHECK_JOB,
    WAIT_SCAN_JOB,
)
from application.works.genres import GENRES_JOB
from application.works.poster import POSTER_JOB
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from bootstrap.settings_seed import env_seed
from domain.jobs.cron import CronSchedule
from domain.jobs.retry import RetryPolicy
from infrastructure.jobs.lane import ExclusiveLane
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.jobs.runner import Pace, run_lane, run_worker
from infrastructure.jobs.signal import PostgresJobSignal

logger = logging.getLogger(__name__)

# Задачі оновлення списку `/downloads` могли лишитися в черзі після його видалення.
OLD_DOWNLOADS_REFRESH_JOB = "downloads_refresh"


async def _forget_old_downloads_refresh(payload: Mapping[str, JsonValue]) -> None:
    """Списку вже нема: задача завершується, нічого не правлячи й не ставлячи далі."""


def job_handlers(container: Container) -> Mapping[str, JobHandler]:
    """Обробники за видом задачі."""
    remux = container.auto_remux
    delivery = container.delivery
    return {
        **({REMUX_JOB: remux.execute} if remux else {}),
        # Зовнішнього каналу нема — доставляти нікуди.
        **({DELIVER_JOB: delivery.execute} if delivery else {}),
        SEARCH_JOB: container.run_search.execute,
        SEARCH_CHECK_JOB: container.search_check.execute,
        SEARCH_DELIVER_JOB: container.deliver_search.execute,
        SEARCH_PROGRESS_JOB: container.search_progress.execute,
        KEYBOARD_RETURN_JOB: container.keyboard_return.execute,
        STREAM_JOB: container.stream_release.execute,
        STREAM_CLEANUP_JOB: container.stream_release.cleanup,
        ONE_VERSION_JOB: container.one_version.execute,
        MEASURE_JOB: container.measure_speed.execute,
        DOWNLOAD_JOB: container.download_release.execute,
        READY_JOB: container.watch_download.execute,
        OLD_DOWNLOADS_REFRESH_JOB: _forget_old_downloads_refresh,
        STREAM_REMOVE_JOB: container.remove_stream.execute,
        DOWNLOAD_REMOVE_JOB: container.remove_download.execute,
        LIBRARY_REFRESH_JOB: container.refresh_libraries.execute,
        NOW_WATCH_JOB: container.now_list.refresh,
        NOW_REFRESH_JOB: container.now_list.refresh,
        WAIT_SCAN_JOB: container.scan_waitlist.execute,
        WAIT_CHECK_JOB: container.check_waiting.execute,
        WAIT_DELIVER_JOB: container.deliver_wait.execute,
        WAIT_VERIFY_JOB: container.auto_done.verify,
        SERIES_SCAN_JOB: container.scan_series.execute,
        SERIES_CHECK_JOB: container.check_series.execute,
        SERIES_NOTIFY_JOB: container.check_series.notify,
        SERIES_ASK_JOB: container.stale_question.ask,
        POSTER_JOB: container.fetch_poster.execute,
        GENRES_JOB: container.backfill_genres.execute,
        DOTS_JOB: container.poster_dots.execute,
        TORRENT_FILE_MEASURE_JOB: container.measure_torrent_file.execute,
        TORRENT_FILE_CLEAN_JOB: container.clean_torrent_file.execute,
    }


class Worker:
    def __init__(
        self, container: Container, handlers: Mapping[str, JobHandler]
    ) -> None:
        settings = container.settings
        self._container = container
        self._poll_interval = timedelta(seconds=settings.worker_poll_seconds)
        self._concurrency = settings.worker_concurrency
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
                container.engine,
                container.clock,
                skip=(REMUX_JOB, SEARCH_CHECK_JOB, TORRENT_FILE_MEASURE_JOB),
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
        # Перевірок у пошуку сотні: вони мають свої місця, щоб решта задач їх не чекала.
        check_handlers = {
            k: v
            for k, v in handlers.items()
            if k in (SEARCH_CHECK_JOB, TORRENT_FILE_MEASURE_JOB)
        }
        self._checks = JobProcessor(
            queue=PostgresJobQueue(
                container.engine,
                container.clock,
                only=(SEARCH_CHECK_JOB, TORRENT_FILE_MEASURE_JOB),
            ),
            handlers=check_handlers,
            retry=retry,
            clock=container.clock,
            worker_id=worker_id,
        )
        self._has_checks = bool(check_handlers)
        # Час, зона й решта розкладу — з бази, щотику: зміна діє без перезапуску.
        self._scheduler = ConfiguredScheduler(
            settings=container.settings_desk,
            queue=container.job_queue,
            clock=container.clock,
            grace=timedelta(seconds=settings.schedule_grace_seconds),
            extra=(
                ScheduleEntry(
                    name="poster_dots",
                    cron=CronSchedule.parse("* * * * *"),
                    kind=DOTS_JOB,
                    payload={},
                ),
                ScheduleEntry(
                    name="work_genres",
                    cron=CronSchedule.parse("*/5 * * * *"),
                    kind=GENRES_JOB,
                    payload={},
                ),
            ),
        )

    async def run(self, stop: asyncio.Event) -> None:
        """Працює до `stop`, потім закриває пул з'єднань."""
        try:
            # Перше оновлення: чинні значення зі `slate.env` стають налаштуваннями в базі; далі діє база.
            await self._container.settings_desk.import_env(
                env_seed(self._container.settings)
            )
            async with asyncio.TaskGroup() as tasks:
                tasks.create_task(
                    run_worker(
                        processor=self._processor,
                        scheduler=self._scheduler,
                        signal=PostgresJobSignal(self._container.engine),
                        pace=Pace(
                            poll_interval=self._poll_interval,
                            concurrency=self._concurrency,
                        ),
                        stop=stop,
                    )
                )
                if self._has_checks:
                    tasks.create_task(
                        run_worker(
                            processor=self._checks,
                            # Розклад веде головний цикл.
                            scheduler=Scheduler(
                                queue=self._container.job_queue,
                                clock=self._container.clock,
                                zone=ZoneInfo(self._container.settings.timezone),
                                entries=(),
                                grace=timedelta(),
                            ),
                            signal=PostgresJobSignal(self._container.engine),
                            pace=Pace(
                                poll_interval=self._poll_interval,
                                concurrency=self._concurrency,
                            ),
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
