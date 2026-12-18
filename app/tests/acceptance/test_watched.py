"""Кроки для features/watched_list.feature і watched_notes.feature."""

import json
from datetime import timedelta
from uuid import UUID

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
from application.ports.messenger import Button
from application.ports.viewing import View
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import Watched, watched

scenarios(
    "features/watched_list.feature",
    "features/watched_notes.feature",
    "features/log_journal.feature",
)


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def parts(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    clock: FakeClock,
    ids: SequentialIds,
) -> Watched:
    return watched(uow, messenger, clock, ids)


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    parts: Watched,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        downloads_list=DownloadsList(
            downloads=FakeDownloads(), messenger=messenger, queue=queue, clock=clock
        ),
        now_list=NowList(
            streamer=FakeStreamer(clock),
            downloads=FakeDownloads(),
            messenger=messenger,
        ),
        watched_list=parts.listing,
        watched_notes=parts.notes,
        log_list=parts.log,
        waitlist=wait_list(uow, messenger),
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
    clock: FakeClock,
    parts: Watched,
) -> HandleChatClick:
    streamer = FakeStreamer(clock)
    downloads = FakeDownloads()
    return HandleChatClick(
        search_clicks=SearchClicks(
            uow=uow,
            messenger=messenger,
            clock=clock,
            queue=queue,
            owned=OwnedLookup(streamer=streamer, downloads=downloads),
            streamer=streamer,
            ids=SequentialIds(start=900),
            waiting=add_to_waitlist(uow, messenger, clock, SequentialIds(start=950)),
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
            listing=NowList(
                streamer=streamer, downloads=downloads, messenger=messenger
            ),
        ),
        wait_clicks=wait_clicks(uow, messenger, queue, clock, SequentialIds(start=800)),
        watched_clicks=parts.clicks,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=SequentialIds(start=600),
    )


def current(messenger: FakeMessenger) -> tuple[str, tuple[tuple[Button, ...], ...]]:
    """Останнє надіслане повідомлення з усіма його редагуваннями: текст і кнопки."""
    assert messenger.sent, "нічого не надіслано"
    message = messenger.sent[-1]
    body, buttons = message.text, message.buttons
    for sent, change in messenger.edits:
        if sent.id == f"m{len(messenger.sent)}":
            body = body if change.text is None else change.text
            buttons = buttons if change.buttons is None else change.buttons
    return body, buttons


def _add_view(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    chat_user_id: str,
    title: str,
    quality: str,
    note: str = "",
    downloaded: bool = False,
) -> None:
    async def add() -> None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))
            assert user is not None
            count = await tx.session.scalar(text("SELECT count(*) FROM views"))
            await tx.viewing.add_view(
                View(
                    id=UUID(int=10_000 + int(count or 0)),
                    user_id=user.id,
                    title=title,
                    quality=quality,
                    tracker="Toloka",
                    info_hash="0" * 40,
                    watched_at=clock.now(),
                    note=note,
                    downloaded=downloaded,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('в базі є людина чату "{chat_user_id}" з роллю "{role}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
    role: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role(role))
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(parsers.parse('людина "{who}" переглянула "{title}" в якості "{quality}"'))
def viewed(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    quality: str,
) -> None:
    _add_view(portal, uow, clock, who, title, quality)


@given(parsers.parse('людина "{who}" додала стрім "{title}" в якості "{quality}"'))
def streamed(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    quality: str,
) -> None:
    _add_view(portal, uow, clock, who, title, quality)


@given(
    parsers.parse('людина "{who}" додала скачування "{title}" в якості "{quality}"')
)
def downloaded(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    who: str,
    title: str,
    quality: str,
) -> None:
    _add_view(portal, uow, clock, who, title, quality, downloaded=True)


@given(parsers.parse("переглянуто {count:d} фільмів"))
def many_views(
    portal: BlockingPortal, uow: UnitOfWorkFactory, clock: FakeClock, count: int
) -> None:
    for number in range(1, count + 1):
        clock.advance(timedelta(minutes=1))
        _add_view(portal, uow, clock, "1002", f"Фільм {number:02d}", "1080p")


@given(
    parsers.parse(
        "переглянуто {count:d} фільмів із назвою й нотаткою по {size:d} символів"
    )
)
def long_views(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    count: int,
    size: int,
) -> None:
    for _ in range(count):
        clock.advance(timedelta(minutes=1))
        _add_view(
            portal, uow, clock, "1002", "Н" * size, "4K Dolby Vision", note="т" * size
        )


def _write(
    portal: BlockingPortal, chat: HandleChatMessage, person: ChatPerson, message: str
) -> None:
    portal.call(chat.execute, person, message)


@given(parsers.re(r'людина "(?P<who>[^"]+)" пише "(?P<message>[^"]*)"$'))
@when(parsers.re(r'людина "(?P<who>[^"]+)" пише "(?P<message>[^"]*)"$'))
def writes(
    portal: BlockingPortal, chat: HandleChatMessage, who: str, message: str
) -> None:
    _write(portal, chat, ChatPerson(who), message)


@given(parsers.parse('людина "{who}" на імʼя "{name}" пише "{message}"'))
@when(parsers.parse('людина "{who}" на імʼя "{name}" пише "{message}"'))
def writes_named(
    portal: BlockingPortal,
    chat: HandleChatMessage,
    who: str,
    name: str,
    message: str,
) -> None:
    _write(portal, chat, ChatPerson(who, name), message)


def _click(
    portal: BlockingPortal, clicks: HandleChatClick, who: str, data: object
) -> None:
    portal.call(clicks.execute, ChatPerson(who), data)


@given(parsers.parse('людина "{who}" тисне під списком "{label}"'))
@when(parsers.parse('людина "{who}" тисне під списком "{label}"'))
def presses(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    who: str,
    label: str,
) -> None:
    _, keyboard = current(messenger)
    found = [b for row in keyboard for b in row if b.text == label]
    assert found, f"кнопки «{label}» нема"
    _click(portal, clicks, who, {"action": found[0].action.value, **found[0].args})


@when(parsers.parse('людина "{who}" натискає дані {data}'))
def presses_data(
    portal: BlockingPortal, clicks: HandleChatClick, who: str, data: str
) -> None:
    _click(portal, clicks, who, json.loads(data))


@when(parsers.parse('людина "{who}" викликає нотатку до "{title}" напряму'))
def calls_note(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    engine: AsyncEngine,
    who: str,
    title: str,
) -> None:
    view_id = _scalar(portal, engine, "SELECT id FROM views WHERE title = :t", t=title)
    assert isinstance(view_id, UUID)
    _click(portal, clicks, who, {"action": "note", "v": view_id.hex})


def _scalar(
    portal: BlockingPortal, engine: AsyncEngine, query: str, **params: str
) -> object:
    async def run() -> object:
        async with engine.connect() as conn:
            return (await conn.execute(text(query), params)).scalar_one()

    return portal.call(run)


@then(parsers.parse('останнє повідомлення каже "{fragment}"'))
def says(messenger: FakeMessenger, fragment: str) -> None:
    body, _ = current(messenger)
    assert fragment in body


@then(parsers.parse('останнє повідомлення не каже "{fragment}"'))
def does_not_say(messenger: FakeMessenger, fragment: str) -> None:
    body, _ = current(messenger)
    assert fragment not in body


@then("під повідомленням нема кнопок")
def no_buttons(messenger: FakeMessenger) -> None:
    assert current(messenger)[1] == ()


@then(parsers.re(r"кнопки під повідомленням: (?P<labels>.+)$"))
def buttons_are(messenger: FakeMessenger, labels: str) -> None:
    found = [b.text for row in current(messenger)[1] for b in row]
    assert found == [label.strip('"') for label in labels.split('", "')]
    # Обмеження notificator: до 5 рядків по 3 кнопки.
    keyboard = current(messenger)[1]
    assert len(keyboard) <= 5
    assert all(len(row) <= 3 for row in keyboard)


@then(parsers.parse('у списку записи з {first:d} по {last:d}, найновіший — "{newest}"'))
def page_is(messenger: FakeMessenger, first: int, last: int, newest: str) -> None:
    lines = current(messenger)[0].splitlines()
    numbers = [
        int(line.split(".")[0]) for line in lines if line.split(".")[0].isdigit()
    ]
    assert numbers == list(range(first, last + 1))
    assert lines[0] == f"{first}. {newest}"


@then("нових повідомлень не було")
def same_message(messenger: FakeMessenger) -> None:
    assert len(messenger.sent) == 1


@then(parsers.parse("повідомлення не довше {limit:d} символів"))
def fits(messenger: FakeMessenger, limit: int) -> None:
    body, _ = current(messenger)
    title = messenger.sent[-1].title
    # Telegram рахує довжину в UTF-16.
    assert len(f"{title}\n{body}".encode("utf-16-le")) // 2 <= limit


@then(parsers.parse("в історії {count:d} записів"))
def history_size(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    assert _scalar(portal, engine, "SELECT count(*) FROM views") == count


@then(parsers.re(r'нотатка "(?P<title>[^"]+)" — "(?P<note>[^"]*)"$'))
def note_is(portal: BlockingPortal, engine: AsyncEngine, title: str, note: str) -> None:
    query = "SELECT coalesce(to_jsonb(v)->>'note', '—') FROM views v WHERE title = :t"
    assert _scalar(portal, engine, query, t=title) == note


@then(parsers.parse('шукали "{query}"'))
def searched(messenger: FakeMessenger, query: str) -> None:
    assert messenger.sent[-1].title.startswith("🔎")
    assert messenger.sent[-1].text == f"Зрозумів, шукаю {query}"


@then("пошуку не було")
def no_search(portal: BlockingPortal, engine: AsyncEngine) -> None:
    query = "SELECT count(*) FROM jobs WHERE kind = 'search'"
    assert _scalar(portal, engine, query) == 0
