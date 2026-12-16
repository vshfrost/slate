"""Кроки для features/job_worker.feature."""

import asyncio
import json
from collections.abc import Iterator
from concurrent.futures import Future

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import AnyHttpUrl, SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.job_queue import JsonValue
from bootstrap.settings import Settings
from bootstrap.worker import build_worker
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.jobs import Handlers

scenarios("features/job_worker.feature")


class Running:
    def __init__(self) -> None:
        self.stop: asyncio.Event | None = None
        self.future: Future[None] | None = None


@pytest.fixture
def handlers() -> Handlers:
    return Handlers()


@pytest.fixture
def running(portal: BlockingPortal) -> Iterator[Running]:
    state = Running()
    yield state
    if state.stop is not None and state.future is not None:
        portal.call(_set, state.stop)
        state.future.result(timeout=10)


async def _set(event: asyncio.Event) -> None:
    event.set()


async def _new_event() -> asyncio.Event:
    return asyncio.Event()


@given(parsers.parse('поставлена задача "{kind}" з даними {data}'))
@when(parsers.parse('ставимо задачу "{kind}" з даними {data}'))
def enqueue(
    portal: BlockingPortal, queue: PostgresJobQueue, kind: str, data: str
) -> None:
    portal.call(lambda: queue.enqueue(kind, json.loads(data)))


@given(
    parsers.parse(
        'запущено воркер з обробником "{kind}" і опитуванням раз на {seconds:d} секунд'
    )
)
@when(
    parsers.parse(
        'запущено воркер з обробником "{kind}" і опитуванням раз на {seconds:d} секунд'
    )
)
def start_worker(
    portal: BlockingPortal,
    engine: AsyncEngine,
    running: Running,
    handlers: Handlers,
    kind: str,
    seconds: int,
) -> None:
    settings = Settings(
        environment="test",
        database_url=SecretStr(engine.url.render_as_string(hide_password=False)),
        worker_poll_seconds=seconds,
        # Налаштування чату обов'язкові, але воркер їх не використовує.
        chat_token=SecretStr("chat-token-for-bdd-0001"),
        notificator_url=AnyHttpUrl("http://notificator:8781"),
        notificator_token=SecretStr("client-token-for-bdd-0002"),
        chat_callback_url=AnyHttpUrl("http://app:8000/chat/action"),
    )
    worker = build_worker(settings, {kind: handlers.handle})
    running.stop = portal.call(_new_event)
    running.future = portal.start_task_soon(worker.run, running.stop)


@then(
    parsers.parse('обробник "{kind}" отримав дані {data} протягом {seconds:d} секунд')
)
def handler_received(
    portal: BlockingPortal, handlers: Handlers, kind: str, data: str, seconds: int
) -> None:
    assert kind == "echo"

    async def wait() -> list[object]:
        for _ in range(seconds * 20):
            if handlers.calls:
                break
            await asyncio.sleep(0.05)
        return list(handlers.calls)

    expected: dict[str, JsonValue] = json.loads(data)
    assert portal.call(wait) == [expected]


@when("воркеру подано сигнал зупинки")
def signal_stop(portal: BlockingPortal, running: Running) -> None:
    assert running.stop is not None
    portal.call(_set, running.stop)


@then(parsers.parse("воркер завершується протягом {seconds:d} секунд"))
def worker_finishes(running: Running, seconds: int) -> None:
    assert running.future is not None
    running.future.result(timeout=seconds)
