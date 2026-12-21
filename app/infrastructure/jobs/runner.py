"""Цикл воркера: розклад → готові задачі одночасно → очікування сповіщення, кінця задачі чи таймера."""

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import timedelta

from application.jobs.processor import JobProcessor
from application.jobs.scheduler import Scheduler
from application.ports.job_queue import Job, JobSignal
from infrastructure.jobs.lane import ExclusiveLane

logger = logging.getLogger(__name__)

# Скільки зупинка чекає розпочаті задачі; docker compose дає на вихід 10 с.
STOP_GRACE = timedelta(seconds=5)


@dataclass(frozen=True, slots=True, kw_only=True)
class Pace:
    """Як часто звіряти чергу без сповіщень і скільки задач виконувати одночасно."""

    poll_interval: timedelta
    concurrency: int


async def run_worker(
    *,
    processor: JobProcessor,
    scheduler: Scheduler,
    signal: JobSignal,
    pace: Pace,
    stop: asyncio.Event,
) -> None:
    """До `pace.concurrency` задач одночасно, доки не спрацює `stop`.

    Після `stop` нових не бере; розпочатим дає `STOP_GRACE`, решту повертає в чергу.
    """
    running: set[asyncio.Task[None]] = set()
    halt = asyncio.ensure_future(stop.wait())
    wake: asyncio.Task[bool] | None = None
    async with signal:
        try:
            while not stop.is_set():
                try:
                    await scheduler.tick()
                    while not stop.is_set() and len(running) < pace.concurrency:
                        job = await processor.claim_next()
                        if job is None:
                            break
                        running.add(asyncio.create_task(_execute(processor, job)))
                    # Очікування сповіщення живе між колами: скасування обірвало б `LISTEN`.
                    if wake is None:
                        wake = asyncio.create_task(signal.wait(pace.poll_interval))
                    await asyncio.wait(
                        {wake, halt, *running}, return_when=asyncio.FIRST_COMPLETED
                    )
                    if wake.done():
                        finished, wake = wake, None
                        finished.result()
                    _collect(running)
                except Exception:
                    # База недоступна чи обірвалось з'єднання: не падаємо, пробуємо знову за інтервал.
                    logger.exception("Збій циклу воркера")
                    await _pause(pace.poll_interval, stop)
        finally:
            for waiter in (wake, halt):
                if waiter is not None:
                    waiter.cancel()
                    await asyncio.gather(waiter, return_exceptions=True)
            await _drain(running)


async def _execute(processor: JobProcessor, job: Job) -> None:
    """Задача з пульсом: поки працює, захоплення поновлюється; скасована вертається в чергу."""
    beat = asyncio.create_task(_beat(processor, job))
    try:
        await processor.execute(job)
    except asyncio.CancelledError:
        await processor.requeue(job)
        raise
    finally:
        beat.cancel()
        await asyncio.wait({beat})


async def _beat(processor: JobProcessor, job: Job) -> None:
    while True:
        await asyncio.sleep(processor.beat_every.total_seconds())
        await processor.keep_alive(job)


def _collect(running: set[asyncio.Task[None]]) -> None:
    """Прибирає завершені; збій запису підсумку лишає задачу покинутою, її поверне тайм-аут."""
    for task in [task for task in running if task.done()]:
        running.discard(task)
        if not task.cancelled() and (error := task.exception()) is not None:
            logger.error("Підсумок задачі не записано", exc_info=error)


async def _drain(running: set[asyncio.Task[None]]) -> None:
    if not running:
        return
    _, unfinished = await asyncio.wait(running, timeout=STOP_GRACE.total_seconds())
    for task in unfinished:
        task.cancel()
    if unfinished:
        await asyncio.wait(unfinished)
    _collect(running)


async def run_lane(
    *, lane: ExclusiveLane, poll_interval: timedelta, stop: asyncio.Event
) -> None:
    """Смуга довгих задач поруч із основним циклом; задачу, що виконується, дочекується."""
    while not stop.is_set():
        try:
            if not await lane.run_next():
                await _pause(poll_interval, stop)
        except Exception:
            logger.exception("Збій смуги ремуксу")
            await _pause(poll_interval, stop)


async def _pause(delay: timedelta, stop: asyncio.Event) -> None:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), delay.total_seconds())
