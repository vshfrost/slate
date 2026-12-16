"""Кроки для features/job_queue.feature."""

import asyncio
import json
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from datetime import timedelta

import anyio
import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from application.ports.job_queue import Job
from domain.jobs.ids import JobId
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.jobs.signal import PostgresJobSignal
from tests.support.clock import FakeClock
from tests.support.jobs import snapshots

scenarios("features/job_queue.feature")

type NewQueue = Callable[[], PostgresJobQueue]


@pytest.fixture
def seen() -> dict[str, object]:
    return {}


@given(parsers.parse('поставлена задача "{kind}" з даними {data}'))
@when(parsers.parse('ставимо задачу "{kind}" з даними {data}'))
def enqueue(
    portal: BlockingPortal, queue: PostgresJobQueue, kind: str, data: str
) -> None:
    portal.call(lambda: queue.enqueue(kind, json.loads(data)))


@given(parsers.parse('поставлена задача "{kind}" на {minutes:d} хвилин уперед'))
def enqueue_later(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    clock: FakeClock,
    kind: str,
    minutes: int,
) -> None:
    run_at = clock.now() + timedelta(minutes=minutes)
    portal.call(lambda: queue.enqueue(kind, {}, run_at=run_at))


@given(parsers.parse('поставлена задача "{kind}" з ключем "{key}"'))
def enqueue_unique(
    portal: BlockingPortal, queue: PostgresJobQueue, kind: str, key: str
) -> None:
    portal.call(lambda: queue.enqueue(kind, {}, unique_key=key))


@when(
    parsers.parse('ставимо задачу "{kind}" з ключем "{key}" двічі'),
)
def enqueue_unique_twice(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    seen: dict[str, object],
    kind: str,
    key: str,
) -> None:
    first = portal.call(lambda: queue.enqueue(kind, {}, unique_key=key))
    second = portal.call(lambda: queue.enqueue(kind, {}, unique_key=key))
    seen["ids"] = (first, second)


@then("друга постановка нічого не створила")
def second_enqueue_is_empty(seen: dict[str, object]) -> None:
    ids = seen["ids"]
    assert isinstance(ids, tuple)
    first, second = ids
    assert isinstance(first, JobId)
    assert second is None


@when(parsers.parse('воркер "{worker}" бере задачу'))
def claim(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    seen: dict[str, object],
    worker: str,
) -> None:
    seen["job"] = portal.call(lambda: queue.claim(worker))


@when(parsers.parse('воркер "{worker}" бере задачу без очікування'))
def claim_without_waiting(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    seen: dict[str, object],
    worker: str,
) -> None:
    async def claim_quickly() -> Job | None:
        with anyio.fail_after(5):
            return await queue.claim(worker)

    seen["job"] = portal.call(claim_quickly)


@given(parsers.parse('воркер "{worker}" взяв і виконав задачу'))
def claim_and_complete(
    portal: BlockingPortal, queue: PostgresJobQueue, worker: str
) -> None:
    async def run() -> None:
        job = await queue.claim(worker)
        assert job is not None
        await queue.complete(job.id, attempt=job.attempts)

    portal.call(run)


@then(
    parsers.parse(
        'воркер отримав задачу "{kind}" з даними {data} і спробою {attempts:d}'
    )
)
def claimed(seen: dict[str, object], kind: str, data: str, attempts: int) -> None:
    job = seen["job"]
    assert isinstance(job, Job)
    assert (job.kind, dict(job.payload), job.attempts) == (
        kind,
        json.loads(data),
        attempts,
    )


@then("воркер нічого не отримав")
def nothing_claimed(seen: dict[str, object]) -> None:
    assert seen["job"] is None


@then(parsers.parse('в черзі одна задача "{kind}" у стані "{state}"'))
def one_job(portal: BlockingPortal, engine: AsyncEngine, kind: str, state: str) -> None:
    jobs = portal.call(snapshots, engine)
    assert [(job.kind, job.state) for job in jobs] == [(kind, state)]


@then(parsers.parse('задача "{kind}" у стані "{state}"'))
def job_in_state(
    portal: BlockingPortal, engine: AsyncEngine, kind: str, state: str
) -> None:
    jobs = [job for job in portal.call(snapshots, engine) if job.kind == kind]
    assert [job.state for job in jobs] == [state]


@given(parsers.parse("поставлено {count:d} задач"))
def enqueue_many(portal: BlockingPortal, queue: PostgresJobQueue, count: int) -> None:
    async def run() -> None:
        for number in range(count):
            await queue.enqueue("search", {"n": number})

    portal.call(run)


@when(
    parsers.parse(
        "{workers:d} воркери одночасно беруть задачі, доки черга не спорожніє"
    )
)
def claim_concurrently(
    portal: BlockingPortal,
    new_queue: NewQueue,
    seen: dict[str, object],
    workers: int,
) -> None:
    async def drain(name: str) -> list[JobId]:
        queue = new_queue()
        taken: list[JobId] = []
        while (job := await queue.claim(name)) is not None:
            taken.append(job.id)
            await asyncio.sleep(0)
        return taken

    async def run() -> list[list[JobId]]:
        return await asyncio.gather(*(drain(f"w{n}") for n in range(workers)))

    seen["taken"] = portal.call(run)


@then(parsers.parse("кожну з {count:d} задач взято рівно один раз"))
def each_taken_once(seen: dict[str, object], count: int) -> None:
    taken = seen["taken"]
    assert isinstance(taken, list)
    counts = Counter(job_id for worker in taken for job_id in worker)
    assert len(counts) == count
    assert set(counts.values()) == {1}


@pytest.fixture
def row_locks(
    portal: BlockingPortal, engine: AsyncEngine
) -> Iterator[list[AsyncConnection]]:
    held: list[AsyncConnection] = []
    yield held

    async def release() -> None:
        for conn in held:
            await conn.rollback()
            await conn.close()

    portal.call(release)


@given(parsers.parse('інший воркер тримає блокування рядка задачі "{kind}"'))
def hold_row_lock(
    portal: BlockingPortal,
    engine: AsyncEngine,
    row_locks: list[AsyncConnection],
    kind: str,
) -> None:
    async def lock() -> None:
        conn = await engine.connect()
        row_locks.append(conn)
        await conn.execute(
            text("SELECT id FROM jobs WHERE kind = :kind FOR UPDATE"), {"kind": kind}
        )

    portal.call(lock)


@pytest.fixture
def signal(portal: BlockingPortal, engine: AsyncEngine) -> Iterator[PostgresJobSignal]:
    signal = PostgresJobSignal(engine)
    yield signal
    portal.call(signal.__aexit__, None, None, None)


@given("воркер слухає чергу")
def listen(portal: BlockingPortal, signal: PostgresJobSignal) -> None:
    portal.call(signal.__aenter__)


@given(parsers.parse("воркер чекає сповіщення до {seconds:g} секунд"))
@when(parsers.parse("воркер чекає сповіщення до {seconds:g} секунди"))
@when(parsers.parse("воркер чекає сповіщення до {seconds:g} секунд"))
def start_waiting(
    portal: BlockingPortal,
    signal: PostgresJobSignal,
    seen: dict[str, object],
    seconds: float,
) -> None:
    seen["waiting"] = portal.start_task_soon(signal.wait, timedelta(seconds=seconds))


@then(parsers.parse("воркер прокидається протягом {seconds:d} секунд"))
def wakes_up(seen: dict[str, object], seconds: int) -> None:
    waiting = seen["waiting"]
    assert isinstance(waiting, Future)
    seen["woken"] = waiting.result(timeout=seconds)


@then("воркера розбудила задача")
def woken_by_job(seen: dict[str, object]) -> None:
    assert seen["woken"] is True


@then("воркера розбудила не задача")
def not_woken_by_job(seen: dict[str, object]) -> None:
    assert seen["woken"] is False
