"""Кроки для features/job_schedule.feature."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.jobs.scheduler import ScheduleEntry, Scheduler
from domain.jobs.cron import CronSchedule
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.jobs import snapshots

scenarios("features/job_schedule.feature")


class Schedule:
    entries: list[ScheduleEntry]
    zone: ZoneInfo = ZoneInfo("UTC")
    grace: timedelta = timedelta(minutes=10)

    def __init__(self) -> None:
        self.entries = []


@pytest.fixture
def schedule() -> Schedule:
    return Schedule()


@pytest.fixture
def new_scheduler(
    new_queue: Callable[[], PostgresJobQueue], clock: FakeClock, schedule: Schedule
) -> Callable[[], Scheduler]:
    """Кожен воркер має власну чергу й власний планувальник."""
    return lambda: Scheduler(
        queue=new_queue(),
        clock=clock,
        zone=schedule.zone,
        entries=schedule.entries,
        grace=schedule.grace,
    )


@given(
    parsers.parse(
        'розклад "{name}": "{expression}" у зоні "{zone}" для задачі "{kind}"'
    )
)
def set_schedule(
    schedule: Schedule, name: str, expression: str, zone: str, kind: str
) -> None:
    schedule.zone = ZoneInfo(zone)
    schedule.entries.append(
        ScheduleEntry(
            name=name, cron=CronSchedule.parse(expression), kind=kind, payload={}
        )
    )


@given(parsers.parse("слот, що минув давніше за {minutes:d} хвилин, не наздоганяють"))
def set_grace(schedule: Schedule, minutes: int) -> None:
    schedule.grace = timedelta(minutes=minutes)


@given(parsers.parse("зараз {stamp} за UTC"))
def set_now(clock: FakeClock, stamp: str) -> None:
    clock.advance(datetime.fromisoformat(stamp).replace(tzinfo=UTC) - clock.now())


@when("воркер перевіряє розклад")
def tick(
    portal: BlockingPortal,
    new_scheduler: Callable[[], Scheduler],
) -> None:
    portal.call(new_scheduler().tick)


@when("два воркери одночасно перевіряють розклад")
def tick_concurrently(
    portal: BlockingPortal,
    new_scheduler: Callable[[], Scheduler],
) -> None:
    async def run() -> tuple[int, int]:
        return await asyncio.gather(new_scheduler().tick(), new_scheduler().tick())

    portal.call(run)


@when(parsers.parse('воркер "{worker}" бере задачу і завершує її'))
def claim_and_complete(
    portal: BlockingPortal, queue: PostgresJobQueue, worker: str
) -> None:
    async def run() -> None:
        job = await queue.claim(worker)
        assert job is not None
        await queue.complete(job.id, attempt=job.attempts)

    portal.call(run)


@then(parsers.parse('в черзі одна задача "{kind}" у стані "{state}"'))
def one_job(portal: BlockingPortal, engine: AsyncEngine, kind: str, state: str) -> None:
    jobs = portal.call(snapshots, engine)
    assert [(job.kind, job.state) for job in jobs] == [(kind, state)]


@then(parsers.parse('в черзі {count:d} задачі "{kind}"'))
@then(parsers.parse('в черзі {count:d} задач "{kind}"'))
def jobs_count(
    portal: BlockingPortal, engine: AsyncEngine, count: int, kind: str
) -> None:
    jobs = portal.call(snapshots, engine)
    assert [job.kind for job in jobs] == [kind] * count


@then("черга порожня")
def queue_is_empty(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert portal.call(snapshots, engine) == []
