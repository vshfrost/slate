"""Кроки для features/now_list, now_refresh, now_download_remove і now_numbers."""

from dataclasses import replace
from datetime import timedelta

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.progress import DownloadsList
from application.download.remove import DownloadClicks
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.now.remove import NowClicks
from application.now.show import NOW_REFRESH_JOB, NOW_WATCH_JOB, NowList
from application.ports.messenger import Button, OutgoingMessage
from application.ports.remux import Remux
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.remux import RemuxState
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios(
    "features/now_list.feature",
    "features/now_refresh.feature",
    "features/now_download_remove.feature",
    "features/now_numbers.feature",
)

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
def listing(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
) -> NowList:
    return NowList(
        streamer=streamer,
        downloads=downloads,
        messenger=messenger,
        queue=queue,
        clock=clock,
        remuxes=uow,
    )


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    listing: NowList,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        downloads_list=DownloadsList(
            downloads=downloads, messenger=messenger, queue=queue, clock=clock
        ),
        now_list=listing,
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


@pytest.fixture
def clicks(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    listing: NowList,
) -> HandleChatClick:
    return HandleChatClick(
        search_clicks=SearchClicks(
            uow=uow,
            messenger=messenger,
            clock=clock,
            queue=queue,
            owned=OwnedLookup(streamer=streamer, downloads=downloads),
            streamer=streamer,
            ids=ids,
            waiting=add_to_waitlist(uow, messenger, clock, ids),
        ),
        download_clicks=DownloadClicks(
            downloads=downloads,
            messenger=messenger,
            clock=clock,
            listing=DownloadsList(
                downloads=downloads, messenger=messenger, queue=queue, clock=clock
            ),
        ),
        now_clicks=NowClicks(
            streamer=streamer,
            messenger=messenger,
            queue=queue,
            clock=clock,
            listing=listing,
        ),
        wait_clicks=wait_clicks(uow, messenger, queue, clock, ids),
        watched_clicks=watched_parts(
            uow, messenger, clock, SequentialIds(start=700)
        ).clicks,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=SequentialIds(start=600),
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
@when(parsers.parse('на стрімі "{name}"'))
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
@when(parsers.parse('скачано "{name}" на {size:d} ГБ'))
def downloaded(downloads: FakeDownloads, name: str, size: int) -> None:
    downloads.put(info_hash_of(name), name=name, size=size * GB, progress=1.0)


@given(parsers.parse('у qBittorrent є чужий торент "{name}"'))
def foreign(downloads: FakeDownloads, name: str) -> None:
    downloads.put(info_hash_of(name), name=name, category="claude")


@given("TorrServer недоступний")
def torrserver_down(streamer: FakeStreamer) -> None:
    streamer.down = True


@given("qBittorrent недоступний")
@when("qBittorrent недоступний")
def qbit_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@given("людина пише /now")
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


@given(
    parsers.parse(
        'качається "{name}": {percent:d}%, {speed:d} МБ/с, ще {eta:d} с, з початку {start:d}%'
    )
)
def downloading_fully(
    downloads: FakeDownloads,
    name: str,
    percent: int,
    speed: int,
    eta: int,
    start: int,
) -> None:
    downloads.put(
        info_hash_of(name),
        name=name,
        progress=percent / 100,
        speed=speed * 1024**2,
        eta=eta,
    )
    downloads.from_start[info_hash_of(name)] = start


@given(parsers.parse('авторемукс "{name}" у стані "{state}"'))
@when(parsers.parse('авторемукс "{name}" у стані "{state}"'))
def remux_state(
    portal: BlockingPortal, uow: UnitOfWorkFactory, name: str, state: str
) -> None:
    async def save() -> None:
        async with uow() as tx:
            await tx.remuxes.save(
                Remux(info_hash=info_hash_of(name), state=RemuxState(state))
            )
            await tx.commit()

    portal.call(save)


@when(parsers.parse('"{name}" докачано до {percent:d}%'))
def progressed(downloads: FakeDownloads, name: str, percent: int) -> None:
    key = info_hash_of(name)
    downloads.items[key] = replace(downloads.items[key], progress=percent / 100)


@when(parsers.parse('"{name}" зник із qBittorrent'))
def vanished(downloads: FakeDownloads, name: str) -> None:
    del downloads.items[info_hash_of(name)]


@when(parsers.parse('"{name}" переходить у категорію "{category}"'))
def recategorised(downloads: FakeDownloads, name: str, category: str) -> None:
    key = info_hash_of(name)
    downloads.items[key] = replace(downloads.items[key], category=category)


@when("qBittorrent знову відповідає")
def qbit_up(downloads: FakeDownloads) -> None:
    downloads.down = False


@when("воркер оновлює /now")
def worker_refreshes(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    clock: FakeClock,
    listing: NowList,
) -> None:
    clock.advance(timedelta(seconds=10))

    async def run() -> None:
        while (job := await queue.claim("test")) is not None:
            assert job.kind in (NOW_WATCH_JOB, NOW_REFRESH_JOB)
            await listing.refresh(job.payload)
            await queue.complete(job.id, attempt=job.attempts)

    portal.call(run)


def _view(messenger: FakeMessenger, number: int) -> tuple[str, list[str]]:
    """Що зараз у повідомленні: надіслане з усіма правками."""
    message = messenger.sent[number - 1]
    shown, keyboard = message.text, message.buttons
    for sent, change in messenger.edits:
        if sent.id == f"m{number}":
            shown = shown if change.text is None else change.text
            keyboard = keyboard if change.buttons is None else change.buttons
    return shown, [b.text for row in keyboard for b in row]


@then(parsers.parse('повідомлення {number:d} показує "{fragment}"'))
def message_shows(messenger: FakeMessenger, number: int, fragment: str) -> None:
    assert fragment in _view(messenger, number)[0]


@then(parsers.parse("повідомлення {number:d} не редагували"))
def not_edited(messenger: FakeMessenger, number: int) -> None:
    assert len(messenger.sent) >= number
    assert [s.id for s, _ in messenger.edits if s.id == f"m{number}"] == []


def _quoted(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split('", "')]


@then(parsers.re(r"кнопки повідомлення (?P<number>\d+): (?P<labels>.+)$"))
def message_buttons(messenger: FakeMessenger, number: str, labels: str) -> None:
    assert _view(messenger, int(number))[1] == _quoted(labels)


@then("оновлення /now не заплановане")
def nothing_scheduled(portal: BlockingPortal, engine: AsyncEngine) -> None:
    async def count() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE state = 'queued'")
            return int((await conn.execute(query)).scalar_one())

    assert portal.call(count) == 0


@given(parsers.parse('людина тисне "{label}"'))
@when(parsers.parse('людина тисне "{label}"'))
def presses(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    """Кнопка з найновішого повідомлення, де така є (з урахуванням правок)."""
    found: list[Button] = []
    for number in range(len(messenger.sent), 0, -1):
        keyboard = messenger.sent[number - 1].buttons
        for sent, change in messenger.edits:
            if sent.id == f"m{number}" and change.buttons is not None:
                keyboard = change.buttons
        found = [b for row in keyboard for b in row if b.text == label]
        if found:
            break
    assert found, f"кнопки «{label}» нема"
    data = {"action": found[0].action.value, **found[0].args}
    portal.call(clicks.execute, ChatPerson("1002"), data)


@then(parsers.parse('останнє повідомлення каже "{fragment}"'))
def last_says(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in messenger.sent[-1].text


@then(parsers.re(r"під списком кнопки: (?P<labels>.+)$"))
def buttons_under(messenger: FakeMessenger, labels: str) -> None:
    buttons = [b.text for row in messenger.sent[-1].buttons for b in row]
    assert buttons == _quoted(labels)


@then("з qBittorrent нічого не видалено")
def nothing_removed(downloads: FakeDownloads, messenger: FakeMessenger) -> None:
    assert len(messenger.sent) > 1, "кнопка нічого не відповіла"
    assert downloads.removed == []


@then(
    parsers.re(
        r'з qBittorrent видалено "(?P<name>[^"]+)" (?P<how>з файлами|без файлів)'
    )
)
def removed_one(downloads: FakeDownloads, name: str, how: str) -> None:
    assert downloads.removed == [(info_hash_of(name), how == "з файлами")]
