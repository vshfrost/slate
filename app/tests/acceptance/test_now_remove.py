"""Кроки для features/now_remove.feature: тека `.strm` — справжня, тимчасова."""

import shutil
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.remove import DownloadClicks
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.library_refresh import LIBRARY_REFRESH_JOB
from application.now.remove import STREAM_REMOVE_JOB, NowClicks, RemoveStream
from application.now.show import NowList
from application.ports.messenger import Button
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.strm import FilesystemStrmLibrary
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.now_view import plain
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios("features/now_remove.feature")


@dataclass
class Library:
    root: Path
    configured: bool = True


@pytest.fixture
def library(tmp_path: Path) -> Library:
    root = tmp_path / "strm"
    root.mkdir()
    return Library(root)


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
def media_server() -> FakeMediaServer:
    return FakeMediaServer()


@pytest.fixture
def listing(
    streamer: FakeStreamer,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> NowList:
    return NowList(
        streamer=streamer,
        downloads=FakeDownloads(),
        messenger=messenger,
        queue=queue,
        clock=clock,
    )


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    listing: NowList,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        now_list=listing,
        waitlist=wait_list(uow, messenger),
        watched_list=watched_parts(uow, messenger, clock, ids).listing,
        watched_notes=watched_parts(uow, messenger, clock, ids).notes,
        log_view=watched_parts(uow, messenger, clock, ids).log,
        find_question=FindQuestion(uow=uow, questioner=messenger, clock=clock),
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
    listing: NowList,
) -> HandleChatClick:
    downloads = FakeDownloads()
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
            queue=queue,
            downloads=downloads,
            messenger=messenger,
            clock=clock,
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


@given(parsers.parse('на стрімі "{name}"'))
def streaming(streamer: FakeStreamer, name: str) -> None:
    streamer.torrents[info_hash_of(name)] = name


@given(parsers.parse('у теці .strm є "{path}" роздачі "{name}"'))
def strm_file(library: Library, path: str, name: str) -> None:
    target = library.root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        f"http://tv.lan:8090/stream?link={info_hash_of(name)}&index=1&play"
    )


@given(parsers.parse('людина "{who}" пише /now'))
def asks_now(portal: BlockingPortal, chat: HandleChatMessage, who: str) -> None:
    portal.call(chat.execute, ChatPerson(who), "/now")


@when(parsers.parse('людина "{who}" тисне "{label}"'))
def presses(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    who: str,
    label: str,
) -> None:
    keyboard = next((m.buttons for m in reversed(messenger.sent) if m.buttons), ())
    found: list[Button] = [b for row in keyboard for b in row if b.text == label]
    assert found, f"кнопки «{label}» нема"
    data = {"action": found[0].action.value, **found[0].args}
    portal.call(clicks.execute, ChatPerson(who), data)


@when(parsers.parse('стрім "{name}" зник із TorrServer'))
def gone(streamer: FakeStreamer, name: str) -> None:
    del streamer.torrents[info_hash_of(name)]


@when("TorrServer зник")
def torrserver_down(streamer: FakeStreamer) -> None:
    streamer.down = True


@given("TorrServer відмовляє прибирати торенти")
def remove_fails(streamer: FakeStreamer) -> None:
    streamer.remove_fails = True


@given("Jellyfin недоступний")
def jellyfin_down(media_server: FakeMediaServer) -> None:
    media_server.down = True


@given("теку .strm не задано")
def not_configured(library: Library) -> None:
    library.configured = False


@given("тека .strm зникла")
def library_gone(library: Library) -> None:
    shutil.rmtree(library.root)


@when("воркер прибирає стрім")
def removes(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    streamer: FakeStreamer,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
    library: Library,
    clock: FakeClock,
) -> None:
    job = portal.call(queue.claim, "test")
    assert job is not None, "задачі прибирання нема"
    assert job.kind == STREAM_REMOVE_JOB
    use_case = RemoveStream(
        streamer=streamer,
        library=FilesystemStrmLibrary(str(library.root))
        if library.configured
        else None,
        messenger=messenger,
        media_server=media_server,
        queue=queue,
        clock=clock,
    )
    portal.call(use_case.execute, job.payload)


@then("задачі прибирання нема")
def no_job(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger
) -> None:
    async def count() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = :kind")
            found = await conn.execute(query, {"kind": STREAM_REMOVE_JOB})
            return int(found.scalar_one())

    assert len(messenger.sent) > 1, "кнопка нічого не відповіла"
    assert portal.call(count) == 0


def _quoted(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split('", "')]


@then(parsers.parse('останнє повідомлення каже "{fragment}"'))
def last_says(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in plain(messenger.sent[-1].text)


@then(parsers.parse('заголовок останнього повідомлення "{title}"'))
def last_title(messenger: FakeMessenger, title: str) -> None:
    assert messenger.sent[-1].title == title
    assert messenger.sent[-1].card is not None


@then(parsers.re(r"кнопки останнього повідомлення: (?P<labels>.+)$"))
def last_buttons(messenger: FakeMessenger, labels: str) -> None:
    buttons = [b.text for row in messenger.sent[-1].buttons for b in row]
    assert buttons == _quoted(labels)


@then(parsers.re(r"торенти на стрімі: (?P<names>.+)$"))
def torrents_left(streamer: FakeStreamer, names: str) -> None:
    assert sorted(streamer.torrents.values()) == sorted(_quoted(names))


@then(parsers.re(r"у теці \.strm лише файли: (?P<paths>.+)$"))
def only_files(library: Library, paths: str) -> None:
    found = [
        p.relative_to(library.root).as_posix() for p in library.root.rglob("*.strm")
    ]
    assert sorted(found) == sorted(_quoted(paths))


@then(parsers.parse('теки "{path}" нема'))
def no_folder(library: Library, path: str) -> None:
    assert not (library.root / path).exists()


@then(parsers.parse('тека "{path}" є'))
def has_folder(library: Library, path: str) -> None:
    assert (library.root / path).is_dir()


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def refreshed(media_server: FakeMediaServer, count: int) -> None:
    assert media_server.refreshes == count


@then(parsers.parse('у тому самому повідомленні "{fragment}"'))
def edited(messenger: FakeMessenger, fragment: str) -> None:
    assert messenger.edits, "редагування нема"
    sent, change = messenger.edits[-1]
    assert sent.id == f"m{len(messenger.sent)}"
    assert fragment in (change.text or "")


@then(parsers.parse('файл "{path}" є'))
def has_file(library: Library, path: str) -> None:
    assert (library.root / path).is_file()


@then(parsers.parse("повтор оновлення стріму заплановано через {seconds:d} секунд"))
def retry_planned(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    async def planned() -> list[object]:
        async with engine.connect() as conn:
            query = text("SELECT run_at FROM jobs WHERE kind = :kind")
            found = await conn.execute(query, {"kind": LIBRARY_REFRESH_JOB})
            return [row[0] for row in found]

    assert portal.call(planned) == [clock.now() + timedelta(seconds=seconds)]
