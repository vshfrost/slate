"""Кроки для features/now_list.feature."""

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.use_cases import ChatPerson, HandleChatMessage
from application.download.progress import DownloadsList
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.now.show import NowList
from application.ports.messenger import OutgoingMessage
from application.search.start import StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of
from tests.support.waitlist import wait_list
from tests.support.watched import watched as watched_parts

scenarios("features/now_list.feature")

GB = 1024**3


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def streamer(clock: FakeClock) -> FakeStreamer:
    return FakeStreamer(clock)


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            catalog=FakeCatalog(),
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        downloads_list=DownloadsList(
            downloads=downloads, messenger=messenger, queue=queue, clock=clock
        ),
        now_list=NowList(streamer=streamer, downloads=downloads, messenger=messenger),
        waitlist=wait_list(uow, messenger),
        watched_list=watched_parts(uow, messenger, clock, ids).listing,
        watched_notes=watched_parts(uow, messenger, clock, ids).notes,
        log_view=watched_parts(uow, messenger, clock, ids).log,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=SequentialIds(start=500),
    )


@given(parsers.parse('в базі є людина чату "{chat_user_id}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role.USER)
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(parsers.parse('на стрімі "{name}"'))
def streaming(streamer: FakeStreamer, name: str) -> None:
    streamer.torrents[info_hash_of(name)] = name


@given(parsers.parse("на стрімі {count:d} фільмів"))
def many_streams(streamer: FakeStreamer, count: int) -> None:
    for n in range(count):
        streamer.torrents[info_hash_of(f"f{n:02d}")] = f"Фільм {n:02d}"


@given(parsers.parse('качається "{name}" на {size:d} ГБ: {percent:d}%'))
def downloading(downloads: FakeDownloads, name: str, size: int, percent: int) -> None:
    downloads.put(info_hash_of(name), name=name, size=size * GB, progress=percent / 100)


@given(parsers.parse('скачано "{name}" на {size:d} ГБ'))
def downloaded(downloads: FakeDownloads, name: str, size: int) -> None:
    downloads.put(info_hash_of(name), name=name, size=size * GB, progress=1.0)


@given(parsers.parse('у qBittorrent є чужий торент "{name}"'))
def foreign(downloads: FakeDownloads, name: str) -> None:
    downloads.put(info_hash_of(name), name=name, category="claude")


@given("TorrServer недоступний")
def torrserver_down(streamer: FakeStreamer) -> None:
    streamer.down = True


@given("qBittorrent недоступний")
def qbit_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@when("людина пише /now")
def asks_now(portal: BlockingPortal, chat: HandleChatMessage) -> None:
    portal.call(chat.execute, ChatPerson("1002"), "/now")


def _last(messenger: FakeMessenger) -> OutgoingMessage:
    assert messenger.sent, "відповіді нема"
    return messenger.sent[-1]


@then(parsers.parse('відповідь містить "{fragment}"'))
def contains(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _last(messenger).text


@then(parsers.parse('відповідь не містить "{fragment}"'))
def lacks(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in _last(messenger).text


@then(parsers.parse('рядок {number:d} містить "{fragment}"'))
def line_contains(messenger: FakeMessenger, number: int, fragment: str) -> None:
    lines = [
        line
        for line in _last(messenger).text.splitlines()
        if line.startswith(f"{number}. ")
    ]
    assert len(lines) == 1, f"рядка {number} нема"
    assert fragment in lines[0]


@then(parsers.re(r"кнопки під списком: (?P<labels>.+)$"))
def list_buttons(messenger: FakeMessenger, labels: str) -> None:
    expected = [value.strip().strip('"') for value in labels.split(",")]
    assert [b.text for row in _last(messenger).buttons for b in row] == expected


@then(parsers.parse("під списком {count:d} кнопок"))
def button_count(messenger: FakeMessenger, count: int) -> None:
    assert sum(len(row) for row in _last(messenger).buttons) == count
