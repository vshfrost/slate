"""Кроки для features/job_retries.feature."""

from dataclasses import replace
from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.jobs.processor import JobProcessor
from application.ports.job_queue import Job
from domain.jobs.retry import RetryPolicy
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.jobs import Handlers, snapshots

scenarios("features/job_retries.feature")


class Settings:
    """Параметри сценарію: політика й тайм-аут задаються кроками `Передумови`."""

    retry = RetryPolicy(
        max_attempts=1, base_delay=timedelta(seconds=1), max_delay=timedelta(seconds=1)
    )


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def handlers() -> Handlers:
    return Handlers()


@given(
    parsers.parse(
        "політика повторів: до {attempts:d} спроб, пауза {seconds:d} секунд, що подвоюється"
    )
)
def set_policy(settings: Settings, attempts: int, seconds: int) -> None:
    settings.retry = RetryPolicy(
        max_attempts=attempts,
        base_delay=timedelta(seconds=seconds),
        max_delay=timedelta(hours=1),
    )


@given(parsers.parse("тайм-аут захопленої задачі {minutes:d} хвилин"))
def set_timeout(settings: Settings, minutes: int) -> None:
    settings.retry = replace(settings.retry, abandoned_after=timedelta(minutes=minutes))


@given(parsers.parse('поставлена задача "{kind}"'))
def enqueue(portal: BlockingPortal, queue: PostgresJobQueue, kind: str) -> None:
    portal.call(lambda: queue.enqueue(kind, {}))


@given(parsers.parse('обробник "{kind}" завжди падає'))
def always_fails(handlers: Handlers, kind: str) -> None:
    assert kind == "ping"
    handlers.always_fail = True


@given(parsers.parse('обробник "{kind}" падає перші {count:d} раз'))
def fails_first(handlers: Handlers, kind: str, count: int) -> None:
    assert kind == "ping"
    handlers.failures = count


def _processor(
    queue: PostgresJobQueue,
    clock: FakeClock,
    settings: Settings,
    handlers: Handlers,
    worker: str,
) -> JobProcessor:
    return JobProcessor(
        queue=queue,
        handlers={"ping": handlers.handle},
        retry=settings.retry,
        clock=clock,
        worker_id=worker,
    )


@when(parsers.parse('воркер "{worker}" обробляє одну задачу'))
def process_one(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    clock: FakeClock,
    settings: Settings,
    handlers: Handlers,
    worker: str,
) -> None:
    processor = _processor(queue, clock, settings, handlers, worker)
    portal.call(processor.run_next)


@given(parsers.parse('воркер "{worker}" узяв задачу і впав'))
def claim_and_crash(
    portal: BlockingPortal, queue: PostgresJobQueue, worker: str
) -> None:
    assert portal.call(lambda: queue.claim(worker)) is not None


class Claimed(dict[str, Job]):
    """Задачі, які воркери взяли й ще тримають у руках, за ім'ям воркера."""


@pytest.fixture
def claimed() -> Claimed:
    return Claimed()


@given(parsers.parse('воркер "{worker}" узяв задачу і завис'))
@given(parsers.parse('воркер "{worker}" узяв задачу і працює над нею'))
def claim_and_hold(
    portal: BlockingPortal, queue: PostgresJobQueue, claimed: Claimed, worker: str
) -> None:
    job = portal.call(lambda: queue.claim(worker))
    assert job is not None
    claimed[worker] = job


@when(parsers.parse('воркер "{worker}" завершує свою спробу успішно'))
def stale_complete(
    portal: BlockingPortal, queue: PostgresJobQueue, claimed: Claimed, worker: str
) -> None:
    job = claimed[worker]
    portal.call(lambda: queue.complete(job.id, attempt=job.attempts))


@when(parsers.parse('воркер "{worker}" повідомляє про збій своєї спроби'))
def stale_fail(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    clock: FakeClock,
    claimed: Claimed,
    worker: str,
) -> None:
    job = claimed[worker]
    portal.call(
        lambda: queue.fail(job.id, "збій", attempt=job.attempts, retry_at=clock.now())
    )


@then(parsers.parse('задачу тримає воркер "{worker}"'))
def held_by(portal: BlockingPortal, engine: AsyncEngine, worker: str) -> None:
    (job,) = portal.call(snapshots, engine)
    assert job.locked_by == worker


@given("покинуті задачі повернуто в чергу")
@when("покинуті задачі повернуто в чергу")
def release_abandoned(
    portal: BlockingPortal, queue: PostgresJobQueue, settings: Settings
) -> None:
    portal.call(
        lambda: queue.release_abandoned(
            older_than=settings.retry.abandoned_after,
            max_attempts=settings.retry.max_attempts,
        )
    )


@then(parsers.parse('задача "{kind}" у стані "{state}" після {attempts:d} спроб'))
@then(parsers.parse('задача "{kind}" у стані "{state}" після {attempts:d} спроби'))
def job_state(
    portal: BlockingPortal, engine: AsyncEngine, kind: str, state: str, attempts: int
) -> None:
    job = _only(portal, engine, kind)
    assert (job.state, job.attempts) == (state, attempts)


@then(
    parsers.parse(
        'задача "{kind}" у стані "{state}" після {attempts:d} спроб з причиною "{reason}"'
    )
)
@then(
    parsers.parse(
        'задача "{kind}" у стані "{state}" після {attempts:d} спроби з причиною "{reason}"'
    )
)
def job_state_with_reason(
    portal: BlockingPortal,
    engine: AsyncEngine,
    kind: str,
    state: str,
    attempts: int,
    reason: str,
) -> None:
    job = _only(portal, engine, kind)
    assert (job.state, job.attempts) == (state, attempts)
    assert job.last_error is not None
    assert reason in job.last_error


@then(parsers.parse("наступна спроба через {seconds:d} секунд"))
def next_attempt_in(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    (job,) = portal.call(snapshots, engine)
    assert job.run_at - clock.now() == timedelta(seconds=seconds)


@then(parsers.parse('обробник "{kind}" викликано {count:d} {word}'))
def handler_calls(handlers: Handlers, kind: str, count: int, word: str) -> None:
    assert kind == "ping"
    assert len(handlers.calls) == count


def _only(portal: BlockingPortal, engine: AsyncEngine, kind: str):  # type: ignore[no-untyped-def]
    jobs = [job for job in portal.call(snapshots, engine) if job.kind == kind]
    assert len(jobs) == 1
    return jobs[0]
