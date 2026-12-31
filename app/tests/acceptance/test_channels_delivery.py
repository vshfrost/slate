"""Кроки для features/channels_delivery.feature: борда й зовнішній канал отримують те саме."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.origin import acting_from
from application.chat.use_cases import ChatPerson
from application.download import replies as download_replies
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.now import replies as now_replies
from application.ports.media import TitleMatch, TrackerState
from application.ports.messenger import (
    MessageEdit,
    OutgoingMessage,
    SentMessage,
    SubjectKind,
)
from application.ports.searches import SearchRecord, SearchRow
from application.ports.torrents import DownloadTorrent
from application.ports.waitlist import WaitEntry
from application.remux import replies as remux_replies
from application.search import replies as search_replies
from application.search.owned import OwnedLookup
from application.search.progress import SEARCH_PROGRESS_JOB, SearchProgress
from application.search.run import INDEX_DOWN, DeliverSearch, RunSearch
from application.search.start import StartSearch
from application.series import replies as series_replies
from application.series.check import CheckSeries
from application.settings.desk import FixedSettings
from application.stream import replies as stream_replies
from application.waitlist import replies as waitlist_replies
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.channels import Channels, board_events, chat_handlers, connect
from tests.support.clock import FakeClock
from tests.support.concurrency import TaskGroupConcurrently
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.profile import search_profile
from tests.support.search import FakeCatalog, FakeIndex, FakeTrackerStatus
from tests.support.torrents import GB, FakeDownloads, FakeStreamer

scenarios("features/channels_delivery.feature")

SEARCH_ID = UUID(int=77)
USER = UserId(UUID(int=5))


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def telegram() -> FakeMessenger:
    return FakeMessenger()


@given("підключено лише борду", target_fixture="channels")
def only_board(
    uow: UnitOfWorkFactory, queue: PostgresJobQueue, clock: FakeClock
) -> Channels:
    return connect(uow, queue, clock, external=None)


@given("підключено борду й Telegram", target_fixture="channels")
def board_and_telegram(
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    telegram: FakeMessenger,
) -> Channels:
    return connect(uow, queue, clock, external=telegram)


@given(parsers.parse('в базі є людина чату "{chat_user_id}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role.USER)
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


# --- відправка ---


def _send(portal: BlockingPortal, channels: Channels, title: str, text: str) -> None:
    portal.call(channels.broadcast.send, OutgoingMessage(title=title, text=text))


@when(parsers.parse('slate повідомляє "{title}" з текстом "{text}"'))
def announce(portal: BlockingPortal, channels: Channels, title: str, text: str) -> None:
    _send(portal, channels, title, text)


@given(
    parsers.parse('slate повідомив "{title}" з текстом "{text}"'),
    target_fixture="sent",
)
def announced(
    portal: BlockingPortal, channels: Channels, title: str, text: str
) -> SentMessage:
    return portal.call(channels.broadcast.send, OutgoingMessage(title=title, text=text))


@when(parsers.parse('slate міняє текст цього повідомлення на "{text}"'))
def edit_text(
    portal: BlockingPortal, channels: Channels, sent: SentMessage, text: str
) -> None:
    portal.call(channels.broadcast.edit, sent, MessageEdit(text=text))


@when(parsers.parse('людина з каналу "{channel}" шукає "{query}"'))
def search_from(
    portal: BlockingPortal,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    channel: str,
    query: str,
) -> None:
    start = StartSearch(
        messenger=channels.broadcast,
        queue=queue,
        ids=SequentialIds(start=800),
        clock=clock,
    )

    async def run() -> None:
        with acting_from(Channel(channel)):
            await start.execute(query, USER, Channel(channel))

    portal.call(run)


# --- результат й помилка пошуку ---


def _record(query: str) -> SearchRecord:
    row = SearchRow(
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
    return SearchRecord(
        id=SEARCH_ID,
        query=query,
        created_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
        message_id="",
        rows=(row,),
        user_id=USER,
    )


@given(
    parsers.parse('збережений пошук "{query}" з однією роздачею'),
    target_fixture="record",
)
def saved_search(
    portal: BlockingPortal, uow: UnitOfWorkFactory, query: str
) -> SearchRecord:
    record = _record(query)

    async def save() -> None:
        async with uow() as tx:
            await tx.searches.save(record)
            await tx.commit()

    portal.call(save)
    return record


def _deliver(
    portal: BlockingPortal, uow: UnitOfWorkFactory, channels: Channels
) -> None:
    deliver = DeliverSearch(uow=uow, messenger=channels.broadcast)
    portal.call(deliver.execute, {"search_id": SEARCH_ID.hex})


@when("результат пошуку доставляється")
def deliver_result(
    portal: BlockingPortal, uow: UnitOfWorkFactory, channels: Channels
) -> None:
    _deliver(portal, uow, channels)


@given("Prowlarr не відповідає")
def index_down(index: FakeIndex) -> None:
    index.down = True


@pytest.fixture
def index() -> FakeIndex:
    return FakeIndex()


@pytest.fixture
def trackers() -> FakeTrackerStatus:
    return FakeTrackerStatus()


@given(parsers.parse('Prowlarr тимчасово не питає трекер "{name}"'))
def tracker_blocked(trackers: FakeTrackerStatus, clock: FakeClock, name: str) -> None:
    trackers.trackers.append(
        TrackerState(
            name=name, enabled=True, blocked_till=clock.now() + timedelta(days=1)
        )
    )


@when(parsers.parse('виконується пошук "{query}"'))
def run_search(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    index: FakeIndex,
    trackers: FakeTrackerStatus,
    query: str,
) -> None:
    streamer = FakeStreamer(clock)
    search = RunSearch(
        uow=uow,
        index=index,
        catalog=FakeCatalog(),
        messenger=channels.broadcast,
        clock=clock,
        **search_profile(),
        queue=queue,
        owned=OwnedLookup(streamer=streamer, downloads=FakeDownloads()),
        concurrently=TaskGroupConcurrently(),
        trackers=trackers,
    )
    payload = {"search_id": SEARCH_ID.hex, "query": query, "user_id": str(USER)}
    portal.call(search.execute, payload)


@then(parsers.parse('на борді й у Telegram є результат пошуку "{query}"'))
def result_everywhere(
    portal: BlockingPortal, uow: UnitOfWorkFactory, telegram: FakeMessenger, query: str
) -> None:
    newest = portal.call(board_events, uow)[0]
    assert query in newest.title
    assert [(m.title, m.text) for m in telegram.sent] == [(newest.title, newest.text)]


@then(parsers.parse('на борді й у Telegram є текст "{text}"'))
def text_everywhere(
    portal: BlockingPortal, uow: UnitOfWorkFactory, telegram: FakeMessenger, text: str
) -> None:
    assert text in portal.call(board_events, uow)[0].text
    assert text in telegram.sent[-1].text


@then(parsers.parse('на борді й у Telegram є примітка "{note}"'))
def note_everywhere(
    portal: BlockingPortal, uow: UnitOfWorkFactory, telegram: FakeMessenger, note: str
) -> None:
    assert f"⚠️ {note}" in portal.call(board_events, uow)[0].text
    assert f"⚠️ {note}" in telegram.sent[-1].text


@then(parsers.parse('на борді й у Telegram є помилка пошуку "{query}"'))
def failure_everywhere(
    portal: BlockingPortal, uow: UnitOfWorkFactory, telegram: FakeMessenger, query: str
) -> None:
    events = portal.call(board_events, uow)
    assert [(e.title, e.text) for e in events] == [
        (search_replies.query_title(query), INDEX_DOWN)
    ]
    assert [(m.title, m.text) for m in telegram.sent] == [
        (search_replies.query_title(query), INDEX_DOWN)
    ]


@then("остання подія борди про пошук")
def event_is_about_search(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    subject = portal.call(board_events, uow)[0].subject
    assert subject is not None
    assert (subject.kind, subject.id) == (SubjectKind.SEARCH, SEARCH_ID.hex)


# --- події ---


def _entry() -> WaitEntry:
    return WaitEntry(
        id=UUID(int=3),
        kind="movie",
        tmdb_id=1,
        ua="Дюна",
        en="Dune",
        year=2021,
        season=None,
        added_at=datetime(2026, 1, 1, 9, 0, tzinfo=UTC),
    )


def _torrent() -> DownloadTorrent:
    return DownloadTorrent(
        info_hash="a" * 40,
        name="Dune",
        category="slate",
        progress=1.0,
        size=GB,
        amount_left=0,
        speed=0,
        eta=None,
    )


def _events(
    channels: Channels, clock: FakeClock
) -> dict[str, Callable[[], OutgoingMessage]]:
    return {
        "додавання": lambda: stream_replies.adding(1),
        "готово в Jellyfin": lambda: download_replies.ready(
            "Dune", refreshed=True, mention=None
        ),
        "ремукс": lambda: remux_replies.message(remux_replies.DONE_TITLE, "Dune"),
        "знахідка з листа": lambda: waitlist_replies.offer(
            _entry(), "o1", ("🎬",), ("Dune 4K",)
        ),
        "видалення": lambda: now_replies.message(
            now_replies.removed("Dune", refreshed=True, torrent_left=False)
        ),
    }


@when(parsers.parse('відбувається подія "{kind}"'))
def event_happens(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    kind: str,
) -> None:
    if kind == "оновлення серіалу":
        series = CheckSeries(
            uow=uow,
            queue=queue,
            clock=clock,
            streamer=FakeStreamer(clock),
            library=None,
            stream_base="",
            media_server=FakeMediaServer(),
            messenger=channels.broadcast,
            settings=FixedSettings(),
            catalog=FakeCatalog(),
        )
        portal.call(series.notify, {"title": "📺 Severance", "text": "нова серія"})
        return
    portal.call(channels.broadcast.send, _events(channels, clock)[kind]())


# --- списки, підказки, питання ---


@when(parsers.parse('людина з Telegram пише "{text}"'))
def types_in_telegram(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
    text: str,
) -> None:
    message, _ = chat_handlers(uow, channels, queue, clock, channel=Channel.TELEGRAM)
    portal.call(message.execute, ChatPerson("1002"), text)


@when(parsers.parse('в Telegram відкривається питання "{question}"'))
def question_in_telegram(
    portal: BlockingPortal, channels: Channels, question: str
) -> None:
    questions: dict[str, Callable[[], OutgoingMessage]] = {
        "прибрати зі стріму": lambda: now_replies.confirm(
            "a" * 40, "Dune", until=1, page=1
        ),
        "прибрати скачування": lambda: download_replies.confirm(
            _torrent(), download_replies.Removal(1), until=1, page=1
        ),
        "чи це той фільм у листі": lambda: waitlist_replies.confirm(
            TitleMatch(tmdb_id=1, kind="movie", title="Dune", year=2021), None, USER
        ),
    }

    async def run() -> None:
        with acting_from(Channel.TELEGRAM):
            await channels.broadcast.send(questions[question]())

    portal.call(run)


@when("на борді відкривається список серіалів")
def list_on_board(portal: BlockingPortal, channels: Channels) -> None:
    async def run() -> None:
        with acting_from(Channel.BOARD):
            await channels.broadcast.send(
                series_replies.listing([], ZoneInfo("Europe/Kyiv"), admin=False)
            )

    portal.call(run)


# --- перевірки ---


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
    assert [(m.title, m.text) for m in telegram.sent][-1] == (title, text)


@then(parsers.parse("Telegram отримав подій: {count:d}"))
def telegram_count(telegram: FakeMessenger, count: int) -> None:
    assert len(telegram.sent) == count


@then(parsers.parse("Telegram змінив повідомлення: {count:d}"))
def telegram_edits(telegram: FakeMessenger, count: int) -> None:
    assert len(telegram.edits) == count


@then(parsers.parse('Telegram отримав правку тексту "{text}"'))
def telegram_edit_text(telegram: FakeMessenger, text: str) -> None:
    assert telegram.edits[-1][1].text == text


@when("воркер оновлює хід пошуку з Telegram")
def progress_from_telegram(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    progress = SearchProgress(
        uow=uow, messenger=channels.broadcast, queue=queue, clock=clock
    )
    jobs = PostgresJobQueue(engine, clock, only=(SEARCH_PROGRESS_JOB,))

    async def run() -> None:
        while (job := await jobs.claim("test")) is not None:
            await progress.execute(job.payload)
            await jobs.complete(job.id, attempt=job.attempts)

    portal.call(run)
