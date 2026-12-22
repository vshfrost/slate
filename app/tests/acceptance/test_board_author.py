"""Кроки для features/board_author.feature: автор дії з борди, теги в Telegram, канал додавання."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.author import BoardAuthor
from application.chat.use_cases import ChatPerson
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.ports.searches import SearchRecord, SearchRow
from application.ports.viewing import View
from application.search.owned import OwnedLookup
from application.search.run import DeliverSearch, RunSearch
from application.search.start import SEARCH_JOB, StartSearch
from application.stream.run import STREAM_JOB
from domain.identity.channel import Channel
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from domain.releases.chain_profile import load_chain_config
from domain.viewing.advisor import load_advisor_config
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.channels import Channels, board_events, chat_handlers, connect
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.torrents import GB, FakeDownloads, FakeStreamer

scenarios("features/board_author.feature")

SEARCH_ID = UUID(int=77)


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def telegram() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def bootstrap() -> list[tuple[str, Role]]:
    return []


@pytest.fixture
def author(uow: UnitOfWorkFactory, bootstrap: list[tuple[str, Role]]) -> BoardAuthor:
    return BoardAuthor(uow=uow, ids=SequentialIds(start=100), bootstrap=bootstrap)


@pytest.fixture
def resolved() -> list[User]:
    return []


def _provision(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    entries: list[tuple[str, Role]],
) -> None:
    provision = ProvisionUsers(uow=uow, ids=SequentialIds(start=10))
    portal.call(
        provision.execute, [ProvisionEntry(ChatUserId(c), r) for c, r in entries]
    )


@given(parsers.parse('bootstrap задав користувачів "{pairs}"'))
def bootstrap_users(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    bootstrap: list[tuple[str, Role]],
    pairs: str,
) -> None:
    entries = [(p.split(":")[0], Role(p.split(":")[1])) for p in pairs.split(",")]
    bootstrap.extend(entries)
    _provision(portal, uow, entries)


_next_id = iter(range(20, 1000))


@given(parsers.parse('в базі є користувач "{chat_user_id}" з роллю "{role}"'))
def user_exists(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str, role: str
) -> None:
    provision = ProvisionUsers(uow=uow, ids=SequentialIds(start=next(_next_id) * 10))
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role(role))
    portal.call(provision.execute, [entry])


@given("визначено автора дії з борди")
@when("визначається автор дії з борди")
def resolve_author(
    portal: BlockingPortal, author: BoardAuthor, resolved: list[User]
) -> None:
    resolved.append(portal.call(author.resolve))


async def _identity(uow: UnitOfWorkFactory, user: User) -> tuple[str, str]:
    async with uow() as tx:
        found = await tx.users.chat_identity(user.id)
    assert found is not None
    return found[0].value, found[1]


@then(parsers.parse('автор дії з борди — людина чату "{chat_user_id}"'))
def author_is(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    resolved: list[User],
    chat_user_id: str,
) -> None:
    assert portal.call(_identity, uow, resolved[-1])[0] == chat_user_id


@then(parsers.parse('автор дії з борди — «Веб-борда» з роллю "{role}"'))
def author_is_board(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    resolved: list[User],
    role: str,
) -> None:
    assert portal.call(_identity, uow, resolved[-1])[1] == "Веб-борда"
    assert resolved[-1].role is Role(role)


@then(parsers.parse("в базі користувачів: {count:d}"))
def users_count(portal: BlockingPortal, uow: UnitOfWorkFactory, count: int) -> None:
    async def count_users() -> int:
        async with uow() as tx:
            return await tx.users.count()

    assert portal.call(count_users) == count


# --- результат дії з борди в Telegram ---


@given("підключено борду й Telegram", target_fixture="channels")
def board_and_telegram(
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    telegram: FakeMessenger,
) -> Channels:
    return connect(uow, queue, clock, external=telegram)


def _row() -> SearchRow:
    return SearchRow(
        title="Дюна 2021 2160p WEB-DL",
        link="https://tracker.example/1",
        indexer="Toloka",
        size=20 * GB,
        seeders=100,
        res="2160p",
        source="web-dl",
        hdr="SDR",
        ua=True,
        advice="піде стрімом",
        check="ок",
    )


def _save_search(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str, channel: Channel
) -> None:
    async def save() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))
            assert user is not None
            record = SearchRecord(
                id=SEARCH_ID,
                query="дюна",
                created_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
                message_id="",
                rows=(_row(),),
                user_id=user.id,
                channel=channel,
            )
            await tx.searches.save(record)
            await tx.commit()

    portal.call(save)


@given(parsers.parse('збережений пошук з борди автора "{chat_user_id}"'))
def search_from_board(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str
) -> None:
    _save_search(portal, uow, chat_user_id, Channel.BOARD)


@given(parsers.parse('збережений пошук з Telegram автора "{chat_user_id}"'))
def search_from_telegram(
    portal: BlockingPortal, uow: UnitOfWorkFactory, chat_user_id: str
) -> None:
    _save_search(portal, uow, chat_user_id, Channel.TELEGRAM)


@when("результат пошуку доставляється")
def deliver_result(
    portal: BlockingPortal, uow: UnitOfWorkFactory, channels: Channels
) -> None:
    deliver = DeliverSearch(uow=uow, messenger=channels.broadcast)
    portal.call(deliver.execute, {"search_id": SEARCH_ID.hex})


@then("Telegram отримав результат без тегу людини")
def telegram_without_mention(telegram: FakeMessenger) -> None:
    assert len(telegram.sent) == 1
    assert telegram.sent[0].mention is None


@then(parsers.parse('Telegram отримав результат із тегом людини "{chat_user_id}"'))
def telegram_with_mention(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    telegram: FakeMessenger,
    chat_user_id: str,
) -> None:
    async def find() -> User | None:
        async with uow() as tx:
            return await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))

    user = portal.call(find)
    assert user is not None
    assert [m.mention for m in telegram.sent] == [user.id]


@then("борда отримала результат")
def board_got_result(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    events = portal.call(board_events, uow)
    assert len(events) == 1
    assert events[0].subject is not None
    assert events[0].subject.id == SEARCH_ID.hex


# --- канал пошуку й додавання ---


@when(parsers.parse('автор з борди шукає "{query}"'))
def board_searches(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    author: BoardAuthor,
    query: str,
) -> None:
    user = portal.call(author.resolve)
    start = StartSearch(
        messenger=channels.broadcast,
        queue=queue,
        ids=SequentialIds(start=SEARCH_ID.int),
        clock=clock,
    )
    portal.call(start.execute, query, user.id, Channel.BOARD)


@when(parsers.parse('виконується пошук "{query}"'))
def run_search(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    query: str,
) -> None:
    job = portal.call(queue.claim, "test")
    assert job is not None
    assert job.kind == SEARCH_JOB
    search = RunSearch(
        uow=uow,
        index=FakeIndex(),
        catalog=FakeCatalog(),
        messenger=channels.broadcast,
        clock=clock,
        chain=load_chain_config({}),
        advisor=load_advisor_config({}),
        space_bytes=70 * GB,
        queue=queue,
        owned=OwnedLookup(streamer=FakeStreamer(clock), downloads=FakeDownloads()),
    )
    portal.call(search.execute, job.payload)


@then(parsers.parse('збережений пошук має канал "{channel}"'))
def search_has_channel(
    portal: BlockingPortal, uow: UnitOfWorkFactory, channel: str
) -> None:
    async def read() -> SearchRecord | None:
        async with uow() as tx:
            return await tx.searches.get(SEARCH_ID)

    record = portal.call(read)
    assert record is not None
    assert record.channel is Channel(channel)


@when(
    parsers.parse(
        'людина "{chat_user_id}" з Telegram натискає «на стрім» першої роздачі'
    )
)
def presses_stream(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    chat_user_id: str,
) -> None:
    _, click = chat_handlers(uow, channels, queue, clock, channel=Channel.TELEGRAM)
    data = {"action": "stream", "search": SEARCH_ID.hex, "n": 1}
    portal.call(click.execute, ChatPerson(chat_user_id), data)


@then(parsers.parse('в задачі додавання канал "{channel}"'))
def job_has_channel(
    portal: BlockingPortal, queue: PostgresJobQueue, channel: str
) -> None:
    payload: Any = portal.call(queue.newest, STREAM_JOB)
    assert payload is not None
    assert payload["channel"] == channel


# --- журнал ---


def _add_view(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    views: list[UUID],
    channel: Channel | None,
) -> None:
    view_id = UUID(int=1000 + len(views))
    views.append(view_id)

    async def add() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId("5001"))
            assert user is not None
            view = View(
                id=view_id,
                user_id=user.id,
                title="Dune",
                quality="4K",
                tracker="Toloka",
                info_hash="a" * 40,
                watched_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
            )
            await tx.viewing.add_view(replace(view, channel=channel))
            await tx.commit()

    portal.call(add)


@pytest.fixture
def views() -> list[UUID]:
    return []


@when(parsers.parse('в журнал додано запис з каналом "{channel}"'))
def view_with_channel(
    portal: BlockingPortal, uow: UnitOfWorkFactory, views: list[UUID], channel: str
) -> None:
    _add_view(portal, uow, views, Channel(channel))


@when("в журнал додано запис без каналу")
def view_without_channel(
    portal: BlockingPortal, uow: UnitOfWorkFactory, views: list[UUID]
) -> None:
    _add_view(portal, uow, views, None)


@then(parsers.parse("канали записів журналу: {expected}"))
def journal_channels(
    portal: BlockingPortal, uow: UnitOfWorkFactory, views: list[UUID], expected: str
) -> None:
    async def read() -> list[Channel | None]:
        async with uow() as tx:
            cards = [await tx.viewing.journal_card(view_id) for view_id in views]
        return [None if card is None else card.channel for card in cards]

    wanted = [
        None if word.strip() == "невідомо" else Channel(word.strip().strip('"'))
        for word in expected.split(",")
    ]
    assert portal.call(read) == wanted
