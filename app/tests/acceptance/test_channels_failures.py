"""Кроки для features/channels_failures.feature: збої зовнішнього каналу й повтори доставки."""

from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.broadcast import DELIVER_JOB
from application.ports.messenger import MessageEdit, OutgoingMessage, SentMessage
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.channels import Channels, board_events, connect, run_jobs
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger

scenarios("features/channels_failures.feature")


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def telegram() -> FakeMessenger:
    return FakeMessenger()


@given("підключено борду й Telegram", target_fixture="channels")
def board_and_telegram(
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    telegram: FakeMessenger,
) -> Channels:
    return connect(uow, queue, clock, external=telegram)


@given("Telegram недоступний")
@when("Telegram недоступний")
def telegram_down(telegram: FakeMessenger) -> None:
    telegram.unavailable = True


@given("Telegram знову працює")
@when("Telegram знову працює")
def telegram_up(telegram: FakeMessenger) -> None:
    telegram.unavailable = False


@given(
    parsers.parse('slate повідомив "{title}" з текстом "{text}"'),
    target_fixture="sent",
)
@when(
    parsers.parse('slate повідомляє "{title}" з текстом "{text}"'),
    target_fixture="sent",
)
def announce(
    portal: BlockingPortal, channels: Channels, title: str, text: str
) -> SentMessage:
    return portal.call(channels.broadcast.send, OutgoingMessage(title=title, text=text))


@given(parsers.parse('slate міняє текст цього повідомлення на "{text}"'))
@when(parsers.parse('slate міняє текст цього повідомлення на "{text}"'))
def edit_text(
    portal: BlockingPortal, channels: Channels, sent: SentMessage, text: str
) -> None:
    portal.call(channels.broadcast.edit, sent, MessageEdit(text=text))


@when(parsers.parse("минає {amount:d} {unit}"))
def time_passes(clock: FakeClock, amount: int, unit: str) -> None:
    hours = unit.startswith("годин")
    clock.advance(timedelta(hours=amount) if hours else timedelta(minutes=amount))


@when("воркер доставляє")
def worker_delivers(portal: BlockingPortal, channels: Channels) -> None:
    run_jobs(portal, channels.worker())


@when(parsers.parse("воркер щогодини пробує доставити, і так {hours:d} годин"))
def hourly_attempts(
    portal: BlockingPortal, channels: Channels, clock: FakeClock, hours: int
) -> None:
    worker = channels.worker()
    for _ in range(hours):
        clock.advance(timedelta(hours=1))
        run_jobs(portal, worker)


@when("задача доставки виконується двічі")
def delivery_runs_twice(
    portal: BlockingPortal, channels: Channels, queue: PostgresJobQueue
) -> None:
    assert channels.delivery is not None
    payload = portal.call(queue.newest, DELIVER_JOB)
    if payload is None:  # доставили одразу: задачу доставки поставили б лише при збої
        payload = {"event_id": portal.call(_newest_event_id, channels)}
        payload |= {"channel": "telegram", "attempt": 1}
    portal.call(channels.delivery.execute, payload)
    portal.call(channels.delivery.execute, payload)


async def _newest_event_id(channels: Channels) -> str:
    return (await board_events(channels.uow))[0].id.hex


@when("воркер доставив подію, але зупинився до підсумку задачі")
def worker_dies_before_completion(
    portal: BlockingPortal, channels: Channels, queue: PostgresJobQueue
) -> None:
    assert channels.delivery is not None
    job = portal.call(queue.claim, "dying-worker")
    assert job is not None
    assert job.kind == DELIVER_JOB
    portal.call(channels.delivery.execute, job.payload)
    # `complete` не викликано: задача лишилась «виконується», як після падіння процесу.


@then(parsers.parse("на борді подій: {count:d}"))
def board_count(portal: BlockingPortal, uow: UnitOfWorkFactory, count: int) -> None:
    assert len(portal.call(board_events, uow)) == count


@then(parsers.parse('остання подія борди: "{title}", "{text}"'))
def board_last(
    portal: BlockingPortal, uow: UnitOfWorkFactory, title: str, text: str
) -> None:
    newest = portal.call(board_events, uow)[0]
    assert (newest.title, newest.text) == (title, text)


@then(parsers.parse('Telegram отримав: "{title}", "{text}"'))
def telegram_got(telegram: FakeMessenger, title: str, text: str) -> None:
    assert [(m.title, m.text) for m in telegram.sent] == [(title, text)]


@then(parsers.parse("Telegram отримав подій: {count:d}"))
def telegram_count(telegram: FakeMessenger, count: int) -> None:
    assert len(telegram.sent) == count


@then(parsers.parse("Telegram змінив повідомлення: {count:d}"))
def telegram_edits(telegram: FakeMessenger, count: int) -> None:
    assert len(telegram.edits) == count


@then(parsers.parse('Telegram отримав правку тексту "{text}"'))
def telegram_edit_text(telegram: FakeMessenger, text: str) -> None:
    assert telegram.edits[-1][1].text == text


@then("доставку в Telegram відкладено")
def delivery_postponed(portal: BlockingPortal, queue: PostgresJobQueue) -> None:
    assert portal.call(queue.newest, DELIVER_JOB) is not None
