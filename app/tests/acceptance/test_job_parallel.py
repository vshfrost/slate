"""Кроки для features/job_parallel.feature, job_long.feature і job_restart.feature."""

from collections.abc import Iterator
from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.jobs.processor import JobHandler
from infrastructure.clock import SystemClock
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.jobs import Gated, JobSnapshot, snapshots
from tests.support.worker import Workers

scenarios(
    "features/job_parallel.feature",
    "features/job_long.feature",
    "features/job_restart.feature",
)

KINDS = ("search", "stream", "download", "check")


class World:
    def __init__(self) -> None:
        self.settings: dict[str, object] = {}


@pytest.fixture
def world() -> World:
    return World()


@pytest.fixture
def gated() -> Gated:
    return Gated()


@pytest.fixture
def workers(
    portal: BlockingPortal, engine: AsyncEngine, gated: Gated
) -> Iterator[Workers]:
    running = Workers(portal, engine)
    yield running

    async def release() -> None:
        gated.gate.set()

    portal.call(release)
    running.close()


def _handlers(gated: Gated) -> dict[str, JobHandler]:
    """`check` і `long` стоять, `stream` — коротка, `broken` падає, решта миттєві."""
    return {
        "check": gated.held("check"),
        "long": gated.held("long"),
        "search_check": gated.held("search_check"),
        "search": gated.quick("search"),
        "stream": gated.brief("stream", 1.5),
        "download": gated.quick("download"),
        "broken": gated.broken("broken"),
    }


@given("запущено воркер із типовими налаштуваннями")
@when("запущено воркер із типовими налаштуваннями")
def start_default(workers: Workers, gated: Gated) -> None:
    workers.start(_handlers(gated))


@given(parsers.parse("запущено воркер з обмеженням {limit:d} одночасні задачі"))
def start_limited(workers: Workers, gated: Gated, limit: int) -> None:
    workers.start(_handlers(gated), worker_concurrency=limit)


@given(parsers.parse("тайм-аут покинутої задачі {seconds:d} секунда"))
def short_timeout(world: World, seconds: int) -> None:
    world.settings["job_abandoned_after_seconds"] = seconds


@given("запущено перший воркер")
@when("запущено другий воркер")
def start_with_world(workers: Workers, gated: Gated, world: World) -> None:
    workers.start(_handlers(gated), **world.settings)


@given(parsers.parse('довга задача "{kind}" уже виконується'))
@given(parsers.parse('коротка задача "{kind}" уже виконується'))
def already_running(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    workers: Workers,
    gated: Gated,
    kind: str,
) -> None:
    _enqueue(portal, queue, kind)
    workers.until(lambda: kind in gated.started, 10)
    assert kind in gated.started


@when(parsers.parse('ставимо в чергу задачі "{kinds}"'))
def enqueue_kinds(portal: BlockingPortal, queue: PostgresJobQueue, kinds: str) -> None:
    for kind in kinds.split(", "):
        _enqueue(portal, queue, kind)


@when(parsers.parse("поставлено {count:d} довгих задач"))
def enqueue_long(portal: BlockingPortal, queue: PostgresJobQueue, count: int) -> None:
    for _ in range(count):
        _enqueue(portal, queue, "long")


def _enqueue(portal: BlockingPortal, queue: PostgresJobQueue, kind: str) -> None:
    # Час черги — справжній: воркер із `build_worker` бере задачі за системним годинником.
    past = SystemClock().now() - timedelta(seconds=1)
    portal.call(lambda: queue.enqueue(kind, {}, run_at=past))


@then(parsers.parse('задачі "{kinds}" виконано, а "{busy}" ще триває'))
def done_while_busy(workers: Workers, gated: Gated, kinds: str, busy: str) -> None:
    wanted = set(kinds.split(", "))
    workers.until(lambda: wanted <= set(gated.finished), 10)
    assert wanted <= set(gated.finished)
    assert busy in gated.started
    assert busy not in gated.finished


@then(parsers.parse("виконуються рівно {count:d} задачі"))
def running_exactly(workers: Workers, gated: Gated, count: int) -> None:
    workers.until(lambda: len(gated.started) >= count, 10)
    # Зайві, якби воркер їх брав, встигли б початися.
    workers.settle(1)
    assert len(gated.started) == count


@when("довгим задачам дають завершитись")
def release_long(portal: BlockingPortal, gated: Gated) -> None:
    async def release() -> None:
        gated.gate.set()

    portal.call(release)


@then(parsers.parse("завершено всі {count:d} задач"))
def all_finished(workers: Workers, gated: Gated, count: int) -> None:
    workers.until(lambda: len(gated.finished) >= count, 10)
    assert len(gated.finished) == count


@when(parsers.parse("минає {seconds:d} секунди роботи"))
def real_time(workers: Workers, seconds: int) -> None:
    workers.settle(seconds)


@then(parsers.parse('задачу "{kind}" запускали {count:d} раз'))
def started_times(gated: Gated, kind: str, count: int) -> None:
    assert gated.started.count(kind) == count


@given(
    parsers.parse('воркер узяв задачу "{kind}" {minutes:d} хвилини тому і його вбили')
)
def killed_worker(
    portal: BlockingPortal, engine: AsyncEngine, kind: str, minutes: int
) -> None:
    then_ = FakeClock(SystemClock().now() - timedelta(minutes=minutes))
    queue = PostgresJobQueue(engine, then_)
    portal.call(lambda: queue.enqueue(kind, {}))
    assert portal.call(lambda: queue.claim("killed-host:1")) is not None


@given("воркер зупиняють")
@when("воркер зупиняють")
def stop_worker(workers: Workers) -> None:
    workers.signal_stop(workers.running[-1])


@then(parsers.parse("воркер зупинився протягом {seconds:d} секунд"))
def stopped(workers: Workers, seconds: int) -> None:
    future = workers.running[-1].future
    workers.until(future.done, seconds)
    assert future.done()


@then(parsers.parse('задача "{kind}" успішна після {attempts:d} спроби'))
@then(parsers.parse('задача "{kind}" успішна після {attempts:d} спроб'))
def succeeded(
    portal: BlockingPortal,
    engine: AsyncEngine,
    workers: Workers,
    gated: Gated,
    kind: str,
    attempts: int,
) -> None:
    # `check` чекає дозволу; у сценарії вбитого воркера його дають тут.
    async def release() -> None:
        gated.gate.set()

    portal.call(release)
    job = _job_when(portal, engine, workers, kind, "succeeded")
    assert (job.state, job.attempts) == ("succeeded", attempts)


@then(parsers.parse('задача "{kind}" чекає в черзі після {attempts:d} спроб'))
def queued_again(
    portal: BlockingPortal,
    engine: AsyncEngine,
    workers: Workers,
    kind: str,
    attempts: int,
) -> None:
    job = _job_when(portal, engine, workers, kind, "queued")
    assert (job.state, job.attempts) == ("queued", attempts)


@then(
    parsers.parse(
        'задача "{kind}" чекає повтору після {attempts:d} спроби з причиною "{reason}"'
    )
)
def waits_retry(
    portal: BlockingPortal,
    engine: AsyncEngine,
    workers: Workers,
    kind: str,
    attempts: int,
    reason: str,
) -> None:
    job = _job_when(portal, engine, workers, kind, "queued")
    assert (job.state, job.attempts) == ("queued", attempts)
    assert job.last_error is not None
    assert reason in job.last_error


def _job_when(
    portal: BlockingPortal,
    engine: AsyncEngine,
    workers: Workers,
    kind: str,
    state: str,
) -> JobSnapshot:
    """Задача виду `kind`, щойно вона дійшла стану `state` (чи за 10 с — яка є)."""

    def read() -> JobSnapshot:
        (job,) = [j for j in portal.call(snapshots, engine) if j.kind == kind]
        return job

    for _ in range(100):
        job = read()
        if job.state == state and (state != "queued" or job.locked_by is None):
            return job
        workers.settle(0.1)
    return read()


@when(parsers.parse("поставлено {count:d} перевірок роздач пошуку"))
def enqueue_search_checks(
    portal: BlockingPortal, queue: PostgresJobQueue, count: int
) -> None:
    for _ in range(count):
        _enqueue(portal, queue, "search_check")


@then(parsers.parse("виконуються рівно {count:d} перевірки роздач"))
def search_checks_running(workers: Workers, gated: Gated, count: int) -> None:
    workers.until(lambda: gated.started.count("search_check") >= count, 10)
    # Зайві, якби воркер їх брав, встигли б початися.
    workers.until(lambda: gated.started.count("search_check") > count, 2)
    assert gated.started.count("search_check") == count


@then(parsers.parse('задачі "{kinds}" виконано, а перевірки роздач ще тривають'))
def done_beside_checks(workers: Workers, gated: Gated, kinds: str) -> None:
    wanted = set(kinds.split(", "))
    workers.until(lambda: wanted <= set(gated.finished), 10)
    assert wanted <= set(gated.finished)
    assert "search_check" not in gated.finished
