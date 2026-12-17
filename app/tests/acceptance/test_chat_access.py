"""Кроки для features/chat_access.feature."""

import json
import logging
from dataclasses import dataclass, field

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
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
from tests.support.search import FakeCatalog
from tests.support.series import series_list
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
            catalog=FakeCatalog(),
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
                streamer=streamer, downloads=FakeDownloads(), messenger=messenger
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


@when(parsers.parse('людина "{chat_user_id}" пише "{text}"'))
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


@when(parsers.parse('людина "{chat_user_id}" натискає кнопку з даними {data}'))
def person_clicks(
    portal: BlockingPortal,
    click_use_case: HandleChatClick,
    chat_user_id: str,
    data: str,
) -> None:
    portal.call(click_use_case.execute, ChatPerson(chat_user_id), json.loads(data))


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
