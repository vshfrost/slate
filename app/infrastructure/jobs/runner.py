"""Цикл воркера: розклад → усі готові задачі → очікування сповіщення або таймера."""

import asyncio
import contextlib
import logging
from datetime import timedelta

from application.jobs.processor import JobProcessor
from application.jobs.scheduler import Scheduler
from application.ports.job_queue import JobSignal
from infrastructure.jobs.lane import ExclusiveLane

logger = logging.getLogger(__name__)


async def run_worker(
    *,
    processor: JobProcessor,
    scheduler: Scheduler,
    signal: JobSignal,
    poll_interval: timedelta,
    stop: asyncio.Event,
) -> None:
    """Працює, доки не спрацює `stop`; задачу, що виконується, дочекується."""
    async with signal:
        while not stop.is_set():
            try:
                await scheduler.tick()
                while not stop.is_set() and await processor.run_next():
                    pass
                await _sleep(signal, poll_interval, stop)
            except Exception:
                # База недоступна чи обірвалось з'єднання: не падаємо, пробуємо знову за інтервал.
                logger.exception("Збій циклу воркера")
                await _pause(poll_interval, stop)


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


async def _sleep(
    signal: JobSignal, poll_interval: timedelta, stop: asyncio.Event
) -> None:
    """Чекає нову задачу, `stop` або кінець інтервалу."""
    wake = asyncio.ensure_future(signal.wait(poll_interval))
    halt = asyncio.ensure_future(stop.wait())
    try:
        await asyncio.wait({wake, halt}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for pending in (wake, halt):
            pending.cancel()
        await asyncio.gather(wake, halt, return_exceptions=True)


async def _pause(delay: timedelta, stop: asyncio.Event) -> None:
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(stop.wait(), delay.total_seconds())
