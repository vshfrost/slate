"""Кроки для features/chat_access.feature."""

import json
import logging
from dataclasses import dataclass, field

import anyio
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
from application.now.show import NowList
from application.ports.messenger import MessengerUnavailable
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.access import ACTION_ROLES, Action
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.series import series_list
from tests.support.telegram import telegram_people
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios("features/chat_access.feature")


@dataclass
class Build:
    version: str = "dev"
    policy: dict[Action, Role] = field(default_factory=lambda: dict(ACTION_ROLES))


@pytest.fixture
def build() -> Build:
    return Build()


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture(autouse=True)
def _capture_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)


def _listing(
    messenger: FakeMessenger, queue: PostgresJobQueue, clock: FakeClock
) -> DownloadsList:
    return DownloadsList(
        downloads=FakeDownloads(), messenger=messenger, queue=queue, clock=clock
    )


@pytest.fixture
def failure() -> list[Exception]:
    return []


@pytest.fixture
def message_use_case(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    build: Build,
    queue: PostgresJobQueue,
    clock: FakeClock,
    ids: SequentialIds,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        downloads_list=_listing(messenger, queue, clock),
        now_list=NowList(
            streamer=FakeStreamer(clock),
            downloads=FakeDownloads(),
            messenger=messenger,
            queue=queue,
            clock=clock,
        ),
        waitlist=wait_list(uow, messenger),
        watched_list=watched_parts(uow, messenger, clock, ids).listing,
        watched_notes=watched_parts(uow, messenger, clock, ids).notes,
        log_view=watched_parts(uow, messenger, clock, ids).log,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version=build.version,
        policy=build.policy,
        ids=SequentialIds(start=500),
    )


@pytest.fixture
def click_use_case(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    build: Build,
    clock: FakeClock,
    queue: PostgresJobQueue,
) -> HandleChatClick:
    streamer = FakeStreamer(clock)
    return HandleChatClick(
        search_clicks=SearchClicks(
            uow=uow,
            messenger=messenger,
            clock=clock,
            queue=queue,
            owned=OwnedLookup(streamer=streamer, downloads=FakeDownloads()),
            streamer=streamer,
            ids=SequentialIds(start=900),
            waiting=add_to_waitlist(uow, messenger, clock, SequentialIds(start=900)),
        ),
        download_clicks=DownloadClicks(
            downloads=FakeDownloads(),
            messenger=messenger,
            clock=clock,
            listing=_listing(messenger, queue, clock),
        ),
        now_clicks=NowClicks(
            streamer=streamer,
            messenger=messenger,
            queue=queue,
            clock=clock,
            listing=NowList(
                streamer=streamer,
                downloads=FakeDownloads(),
                messenger=messenger,
                queue=queue,
                clock=clock,
            ),
        ),
        wait_clicks=wait_clicks(uow, messenger, queue, clock, SequentialIds(start=800)),
        watched_clicks=watched_parts(
            uow, messenger, clock, SequentialIds(start=700)
        ).clicks,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version=build.version,
        policy=build.policy,
        ids=SequentialIds(start=600),
    )


@given(parsers.parse('збірка має версію "{version}"'))
def build_version(build: Build, version: str) -> None:
    build.version = version


@given(parsers.parse('в базі є користувач "{chat_user_id}" з роллю "{role}"'))
def user_exists(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
    role: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role(role))
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(parsers.parse('дія "{action}" вимагає роль "{role}"'))
def action_requires(build: Build, action: str, role: str) -> None:
    build.policy[Action(action)] = Role(role)


@given("політика доступу порожня")
def empty_policy(build: Build) -> None:
    build.policy.clear()


@given("канал повідомлень недоступний")
def channel_down(messenger: FakeMessenger) -> None:
    messenger.unavailable = True


@when(parsers.re(r'людина "(?P<chat_user_id>[^"]*)" пише "(?P<text>[^"]*)"$'))
def person_writes(
    portal: BlockingPortal,
    message_use_case: HandleChatMessage,
    failure: list[Exception],
    chat_user_id: str,
    text: str,
) -> None:
    try:
        portal.call(message_use_case.execute, ChatPerson(chat_user_id), text)
    except MessengerUnavailable as error:
        failure.append(error)


@when(
    parsers.re(
        r'людина "(?P<chat_user_id>[^"]*)" натискає кнопку з даними (?P<data>.+)'
    )
)
def person_clicks(
    portal: BlockingPortal,
    click_use_case: HandleChatClick,
    chat_user_id: str,
    data: str,
) -> None:
    portal.call(click_use_case.execute, ChatPerson(chat_user_id), json.loads(data))


@when(parsers.parse('людина "{chat_user_id}" з імʼям "{name}" пише "{text}"'))
def named_person_writes(
    portal: BlockingPortal,
    message_use_case: HandleChatMessage,
    chat_user_id: str,
    name: str,
    text: str,
) -> None:
    portal.call(message_use_case.execute, ChatPerson(chat_user_id, name), text)


@when(
    parsers.parse(
        'людина "{chat_user_id}" з імʼям "{name}" натискає кнопку з даними {data}'
    )
)
def named_person_clicks(
    portal: BlockingPortal,
    click_use_case: HandleChatClick,
    chat_user_id: str,
    name: str,
    data: str,
) -> None:
    person = ChatPerson(chat_user_id, name)
    portal.call(click_use_case.execute, person, json.loads(data))


@when(
    parsers.parse(
        'людина "{chat_user_id}" з імʼям "{name}" одночасно пише "{message}" двічі'
    )
)
def writes_twice_at_once(
    portal: BlockingPortal,
    engine: AsyncEngine,
    message_use_case: HandleChatMessage,
    chat_user_id: str,
    name: str,
    message: str,
) -> None:
    """Замок на telegram_users тримає обидва запити, доки кожен не дійде до запису.

    Так обидва гарантовано встигають побачити, що людини ще нема.
    """

    async def blocked() -> int:
        query = text(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND wait_event_type = 'Lock'"
        )
        async with engine.connect() as conn:
            return await conn.scalar(query) or 0

    async def run() -> None:
        person = ChatPerson(chat_user_id, name)
        async with engine.connect() as guard:
            exists = await guard.scalar(text("SELECT to_regclass('telegram_users')"))
            assert exists, "таблиці telegram_users нема"
            await guard.execute(text("LOCK TABLE telegram_users IN EXCLUSIVE MODE"))
            async with anyio.create_task_group() as tasks:
                for _ in range(2):
                    tasks.start_soon(message_use_case.execute, person, message)
                with anyio.fail_after(10):
                    # Чекаємо стану бази: події, яку можна було б чекати, нема.
                    while await blocked() < 2:  # noqa: ASYNC110
                        await anyio.sleep(0.01)
                await guard.commit()

    portal.call(run)


@then(parsers.parse('надіслано повідомлення з заголовками "{titles}"'))
def messages_titled(messenger: FakeMessenger, titles: str) -> None:
    # Заголовок вітання сам містить кому, тому порівнюємо склеєний рядок.
    assert ", ".join(m.title for m in messenger.sent) == titles


@then("нічого не надіслано")
def nothing_sent(messenger: FakeMessenger) -> None:
    assert messenger.sent == []


@then(parsers.parse('серед надісланих "{first}" {once:d}, а "{second}" {twice:d}'))
def sent_counts(
    messenger: FakeMessenger, first: str, once: int, second: str, twice: int
) -> None:
    titles = [m.title for m in messenger.sent]
    assert (titles.count(first), titles.count(second)) == (once, twice)


@then(
    parsers.parse(
        'в telegram_users людина "{chat_user_id}" має імʼя "{name}" і роль "{role}"'
    )
)
def stored_person(
    portal: BlockingPortal,
    engine: AsyncEngine,
    chat_user_id: str,
    name: str,
    role: str,
) -> None:
    people = telegram_people(portal, engine)
    assert [(p[2], p[3]) for p in people if p[0] == chat_user_id] == [(name, role)]


@then(parsers.re(r"в telegram_users (?P<count>\d+) (?:людина|людини|людей)"))
def stored_count(portal: BlockingPortal, engine: AsyncEngine, count: str) -> None:
    assert len(telegram_people(portal, engine)) == int(count)


@then(parsers.re(r"в базі (?P<count>\d+) користувачі"))
def accounts_count(portal: BlockingPortal, engine: AsyncEngine, count: str) -> None:
    async def fetch() -> int:
        async with engine.connect() as conn:
            return await conn.scalar(text("SELECT count(*) FROM users")) or 0

    assert portal.call(fetch) == int(count)


@then(
    parsers.re(
        r'надіслано одне повідомлення з заголовком "(?P<title>[^"]*)" '
        r'і текстом "(?P<text>[^"]*)"$'
    )
)
def one_message_with_text(messenger: FakeMessenger, title: str, text: str) -> None:
    assert [(m.title, m.text) for m in messenger.sent] == [(title, text)]


@then(parsers.re(r'надіслано одне повідомлення з заголовком "(?P<title>[^"]*)"$'))
def one_message_with_title(messenger: FakeMessenger, title: str) -> None:
    assert [m.title for m in messenger.sent] == [title]


@then(parsers.parse('жодне надіслане повідомлення не містить "{fragment}"'))
def nothing_contains(messenger: FakeMessenger, fragment: str) -> None:
    assert messenger.sent, "нічого не надіслано"
    for message in messenger.sent:
        assert fragment not in message.title
        assert fragment not in message.text


def _denials(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if "access denied" in r.getMessage()]


@then(
    parsers.parse(
        'в лозі є подія про відмову людині "{chat_user_id}" з причиною "{reason}"'
    )
)
def denial_logged(
    caplog: pytest.LogCaptureFixture, chat_user_id: str, reason: str
) -> None:
    lines = [
        line
        for line in _denials(caplog)
        if f"chat_user_id={chat_user_id} " in line and f"reason={reason}" in line
    ]
    assert len(lines) == 1


@then("в лозі немає подій про відмову")
def no_denials(caplog: pytest.LogCaptureFixture) -> None:
    assert _denials(caplog) == []


@then(parsers.parse('жоден запис у лозі не містить "{fragment}"'))
def log_never_contains(caplog: pytest.LogCaptureFixture, fragment: str) -> None:
    # Власні логи pytest-bdd (назви кроків зі сценарію) — не лог застосунку.
    own = [r for r in caplog.records if not r.name.startswith("pytest_bdd")]
    assert own, "у лозі застосунку нічого нема: перевірка порожня"
    for record in own:
        assert fragment not in record.getMessage()
        assert fragment not in str(record.args)


@then(parsers.parse('use case завершується помилкою "{message}"'))
def use_case_failed(failure: list[Exception], message: str) -> None:
    assert [str(error) for error in failure] == [message]
