"""Кроки для features/channels_card.feature: картка пошуку в розсилці."""

from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    MessageEdit,
    OutgoingMessage,
    SentMessage,
)
from domain.identity.access import Action
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.channels import Channels, board_events, connect, run_jobs
from tests.support.clock import FakeClock
from tests.support.messenger import FakeMessenger

scenarios("features/channels_card.feature")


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
def telegram_down(telegram: FakeMessenger) -> None:
    telegram.unavailable = True


@when("Telegram знову працює")
def telegram_up(telegram: FakeMessenger) -> None:
    telegram.unavailable = False


def _card(label: str) -> tuple[CardBlock, ...]:
    button = Button(label, Action.STREAM, {"search": "s1", "n": 1}, primary=True)
    return (
        CardBlock(BlockKind.HEADING, "Українською"),
        CardBlock(BlockKind.BUTTONS, buttons=(button,)),
    )


def _labels(card: tuple[CardBlock, ...] | None) -> list[str]:
    assert card is not None, "картки нема"
    return [b.text for block in card for b in block.buttons]


@given(
    parsers.parse('slate повідомив карткою "{title}" з кнопкою "{label}"'),
    target_fixture="sent",
)
@when(
    parsers.parse('slate повідомляє карткою "{title}" з кнопкою "{label}"'),
    target_fixture="sent",
)
def announce_card(
    portal: BlockingPortal, channels: Channels, title: str, label: str
) -> SentMessage:
    message = OutgoingMessage(title=title, text="Текст", card=_card(label))
    return portal.call(channels.broadcast.send, message)


@when(parsers.parse('slate міняє картку на кнопку "{label}"'))
def edit_card(
    portal: BlockingPortal, channels: Channels, sent: SentMessage, label: str
) -> None:
    portal.call(channels.broadcast.edit, sent, MessageEdit(card=_card(label)))


@when(parsers.parse("минає {amount:d} хвилин"))
def minutes_pass(clock: FakeClock, amount: int) -> None:
    clock.advance(timedelta(minutes=amount))


@when("воркер доставляє")
def worker_delivers(portal: BlockingPortal, channels: Channels) -> None:
    run_jobs(portal, channels.worker())


@then(parsers.parse('Telegram отримав картку з кнопкою "{label}"'))
def telegram_got_card(telegram: FakeMessenger, label: str) -> None:
    assert [_labels(m.card) for m in telegram.sent] == [[label]]


@then(parsers.parse('Telegram отримав правку картки з кнопкою "{label}"'))
def telegram_got_edit(telegram: FakeMessenger, label: str) -> None:
    assert [_labels(change.card) for _, change in telegram.edits][-1] == [label]


@then(parsers.parse('подія борди зберегла картку з кнопкою "{label}"'))
def board_kept_card(portal: BlockingPortal, uow: UnitOfWorkFactory, label: str) -> None:
    (event,) = portal.call(board_events, uow)
    assert _labels(event.card) == [label]
