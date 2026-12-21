"""Кроки для features/download_progress.feature і download_remove.feature."""

from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.progress import REFRESH_JOB, DownloadsList
from application.download.remove import (
    DOWNLOAD_REMOVE_JOB,
    DownloadClicks,
    RemoveDownload,
)
from application.download.watch import READY_JOB, WatchDownload, ready_payload
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.jobs.processor import JobHandler
from application.library_refresh import LIBRARY_REFRESH_JOB, RefreshLibraries
from application.now.remove import NowClicks
from application.now.show import NowList
from application.ports.job_queue import JsonValue
from application.ports.library import MediaServerUnavailable
from application.ports.messenger import Button
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.downloads import FilesystemDownloadsFolder
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios("features/download_progress.feature", "features/download_remove.feature")

GB = 1024**3


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def media_server() -> FakeMediaServer:
    return FakeMediaServer()


@pytest.fixture
def listing(
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> DownloadsList:
    return DownloadsList(
        downloads=downloads, messenger=messenger, queue=queue, clock=clock
    )


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    listing: DownloadsList,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        downloads_list=listing,
        now_list=NowList(
            streamer=FakeStreamer(clock), downloads=FakeDownloads(), messenger=messenger
        ),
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
    downloads: FakeDownloads,
    listing: DownloadsList,
) -> HandleChatClick:
    streamer = FakeStreamer(clock)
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
            listing=listing,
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


@pytest.fixture
def disk(tmp_path: Path) -> Path:
    """Тека скачувань, як її бачить worker; `media` поруч — фільми людини."""
    root = tmp_path / "downloads"
    for folder in (root / "movies", root / "shows", tmp_path / "media" / "movies"):
        folder.mkdir(parents=True)
    return root


@given(parsers.parse('в базі є людина чату "{chat_user_id}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role.USER)
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(
    parsers.parse(
        'качається "{name}" на {size:d} ГБ: {percent:d}%, з початку {start:d}%, '
        "{speed:d} байт/с, лишилось {eta:d} с"
    )
)
def downloading(
    downloads: FakeDownloads,
    name: str,
    size: int,
    percent: int,
    start: int,
    speed: int,
    eta: int,
) -> None:
    downloads.put(
        name, name=name, size=size * GB, progress=percent / 100, speed=speed, eta=eta
    )
    downloads.from_start[name] = start


@given(parsers.parse('скачано "{name}" на {size:d} ГБ'))
def downloaded(downloads: FakeDownloads, name: str, size: int) -> None:
    downloads.put(name, name=name, size=size * GB, progress=1.0)


@when(parsers.parse('скачано вже {percent:d}% "{name}"'))
def advanced(downloads: FakeDownloads, percent: int, name: str) -> None:
    downloads.put(
        name,
        name=name,
        size=20 * GB,
        progress=percent / 100,
        speed=5242880,
        eta=720,
    )


@given(parsers.parse('у qBittorrent є чужий торент "{name}"'))
def foreign(downloads: FakeDownloads, name: str) -> None:
    downloads.put(name, name=name, category="claude")


@given("qBittorrent недоступний")
@when("qBittorrent зник")
def qbit_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@given("Jellyfin недоступний")
def jellyfin_down(media_server: FakeMediaServer) -> None:
    media_server.down = True


@given("людина відкриває /downloads")
@when("людина відкриває /downloads")
def opens(portal: BlockingPortal, chat: HandleChatMessage) -> None:
    portal.call(chat.execute, ChatPerson("1002"), "/downloads")


def _shown(messenger: FakeMessenger) -> str:
    assert messenger.sent, "повідомлення зі списком нема"
    return messenger.sent[-1].text


@then(parsers.parse('список містить "{fragment}"'))
def list_has(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _shown(messenger)


@then(parsers.parse('список не містить "{fragment}"'))
def list_has_not(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in _shown(messenger)


def _buttons(messenger: FakeMessenger) -> list[Button]:
    assert messenger.sent, "повідомлення нема"
    return [button for row in messenger.sent[-1].buttons for button in row]


def _labels(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split(",")]


@then(parsers.re(r"кнопки списку: (?P<labels>.+)$"))
@then(parsers.re(r"останнє повідомлення має кнопки: (?P<labels>.+)$"))
def has_buttons(messenger: FakeMessenger, labels: str) -> None:
    assert [b.text for b in _buttons(messenger)] == _labels(labels)


def _pending(portal: BlockingPortal, engine: AsyncEngine, kind: str) -> list[object]:
    async def read() -> list[object]:
        async with engine.connect() as conn:
            query = text(
                "SELECT run_at FROM jobs WHERE kind = :kind AND state = 'queued'"
            )
            return [row[0] for row in await conn.execute(query, {"kind": kind})]

    return portal.call(read)


@then(parsers.parse("до оновлення списку {seconds:d} секунд"))
def refresh_in(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    expected = [clock.now() + timedelta(seconds=seconds)]
    assert _pending(portal, engine, REFRESH_JOB) == expected


@then("оновлення списку не заплановано")
def no_refresh(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger
) -> None:
    assert messenger.sent, "списку нема"
    assert _pending(portal, engine, REFRESH_JOB) == []


@then("оновлювати список ще рано")
def too_early(portal: BlockingPortal, queue: PostgresJobQueue) -> None:
    assert portal.call(queue.claim, "test") is None


def _run_due(
    portal: BlockingPortal, queue: PostgresJobQueue, kind: str, handler: JobHandler
) -> None:
    job = portal.call(queue.claim, "test")
    assert job is not None, f"задачі {kind} нема"
    assert job.kind == kind
    portal.call(handler, job.payload)

    async def done() -> None:
        await queue.complete(job.id, attempt=job.attempts)

    portal.call(done)


@when("воркер оновлює список")
def refreshes(
    portal: BlockingPortal, queue: PostgresJobQueue, listing: DownloadsList
) -> None:
    _run_due(portal, queue, REFRESH_JOB, listing.refresh)


@then(parsers.parse('у тому самому повідомленні "{fragment}"'))
def edited(messenger: FakeMessenger, fragment: str) -> None:
    assert messenger.edits, "редагування нема"
    sent, change = messenger.edits[-1]
    assert sent.id == "m1"
    assert fragment in (change.text or "")
    assert len(messenger.sent) == 1


@then("повідомлення не редагували")
def not_edited(messenger: FakeMessenger) -> None:
    assert messenger.edits == []


@given(parsers.parse('за скачуванням "{name}" стежать'))
def watched(
    portal: BlockingPortal, queue: PostgresJobQueue, clock: FakeClock, name: str
) -> None:
    async def enqueue() -> None:
        kind, payload = ready_payload(name, "v1", name)
        await queue.enqueue(kind, payload, run_at=clock.now() + timedelta(seconds=30))

    portal.call(enqueue)


@when("воркер перевіряє готовність")
def checks_ready(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    clock: FakeClock,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
) -> None:
    watch = WatchDownload(
        downloads=downloads,
        messenger=messenger,
        queue=queue,
        clock=clock,
        media_server=media_server,
    )
    _run_due(portal, queue, READY_JOB, watch.execute)


@then("про готовність не повідомляли")
def not_told(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger
) -> None:
    assert messenger.sent == []


@then(parsers.parse('надіслано "{title}" з текстом "{body}"'))
def told(messenger: FakeMessenger, title: str, body: str) -> None:
    expected = [(title, body.replace("\\n", "\n"))]
    assert [(m.title, m.text) for m in messenger.sent] == expected


@then("повідомлення без тегу")
def untagged(messenger: FakeMessenger) -> None:
    assert [m.mention for m in messenger.sent] == [None]


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def refreshed(media_server: FakeMediaServer, count: int) -> None:
    assert media_server.refreshes == count


@then("перевірку готовності не заплановано")
def no_watch(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _pending(portal, engine, READY_JOB) == []


@when(parsers.parse('людина тисне "{label}"'))
def presses(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    keyboard = next((m.buttons for m in reversed(messenger.sent) if m.buttons), ())
    found = [b for row in keyboard for b in row if b.text == label]
    assert found, f"кнопки «{label}» нема"
    data = {"action": found[0].action.value, **found[0].args}
    portal.call(clicks.execute, ChatPerson("1002"), data)


@when(parsers.parse('"{name}" перенесли в іншу категорію'))
def moved(downloads: FakeDownloads, name: str) -> None:
    downloads.put(name, name=name, category="claude", progress=1.0)


@then("нічого не прибрано")
def nothing_removed(messenger: FakeMessenger, downloads: FakeDownloads) -> None:
    assert len(messenger.sent) > 1, "кнопка нічого не відповіла"
    assert downloads.removed == []


@then(parsers.re(r'"(?P<name>[^"]+)" прибрано (?P<how>разом із файлами|без файлів)'))
def removed(downloads: FakeDownloads, name: str, how: str) -> None:
    assert downloads.removed == [(name, how == "разом із файлами")]


@then(parsers.parse('останнє повідомлення каже "{fragment}"'))
def last_says(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in messenger.sent[-1].text


@when("воркер видаляє скачане")
def removes_download(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    clock: FakeClock,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
    disk: Path,
) -> None:
    async def handle(payload: Mapping[str, JsonValue]) -> None:
        await RemoveDownload(
            downloads=downloads,
            folder=FilesystemDownloadsFolder(str(disk)),
            messenger=messenger,
            media_server=media_server,
            queue=queue,
            clock=clock,
        ).execute(payload)

    _run_due(portal, queue, DOWNLOAD_REMOVE_JOB, handle)


def _jobs(portal: BlockingPortal, engine: AsyncEngine, kind: str) -> int:
    return len(_pending(portal, engine, kind))


@then("задачі видалення скачаного нема")
def no_removal_job(
    portal: BlockingPortal, engine: AsyncEngine, downloads: FakeDownloads
) -> None:
    assert downloads.removed, "торент не прибрано"
    assert _jobs(portal, engine, DOWNLOAD_REMOVE_JOB) == 0


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def reread(media_server: FakeMediaServer, count: int) -> None:
    assert media_server.refreshes == count


@then(parsers.parse('у тому самому повідомленні про видалення "{fragment}"'))
def removal_says(messenger: FakeMessenger, fragment: str) -> None:
    assert messenger.edits, "редагування нема"
    sent, change = messenger.edits[-1]
    assert sent.id == f"m{len(messenger.sent)}"
    assert fragment in (change.text or "")


@given(parsers.parse('у теці скачувань є "{path}" роздачі "{name}"'))
def on_disk(downloads: FakeDownloads, disk: Path, path: str, name: str) -> None:
    target = disk / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"video")
    downloads.files.setdefault(name, []).append(target)


@then(parsers.re(r"у теці скачувань лише файли: (?P<paths>.+)$"))
def disk_files(disk: Path, paths: str) -> None:
    found = [p.relative_to(disk).as_posix() for p in disk.rglob("*") if p.is_file()]
    assert sorted(found) == sorted(p.strip('"') for p in paths.split(", "))


@then("у фільмах людини нічого не зʼявилось")
def human_untouched(disk: Path) -> None:
    assert [p for p in (disk.parent / "media").rglob("*") if p.is_file()] == []


@then(parsers.parse('у повідомленні про видалення нема "{fragment}"'))
def removal_silent(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in (messenger.edits[-1][1].text or "")


@then(parsers.parse("повтор оновлення Jellyfin заплановано через {seconds:d} секунд"))
def retry_planned(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    expected = [clock.now() + timedelta(seconds=seconds)]
    assert _pending(portal, engine, LIBRARY_REFRESH_JOB) == expected


@when("Jellyfin знову відповідає")
def jellyfin_back(media_server: FakeMediaServer) -> None:
    media_server.down = False


@when("воркер повторює оновлення Jellyfin")
def retries_refresh(
    portal: BlockingPortal, queue: PostgresJobQueue, media_server: FakeMediaServer
) -> None:
    handler = RefreshLibraries(media_server=media_server).execute
    _run_due(portal, queue, LIBRARY_REFRESH_JOB, handler)


@then("повтор оновлення Jellyfin кидає збій")
def retry_fails(
    portal: BlockingPortal, queue: PostgresJobQueue, media_server: FakeMediaServer
) -> None:
    job = portal.call(queue.claim, "test")
    assert job is not None, "задачі повтору нема"
    assert job.kind == LIBRARY_REFRESH_JOB
    with pytest.raises(MediaServerUnavailable):
        portal.call(RefreshLibraries(media_server=media_server).execute, job.payload)


@then("у теці скачувань нема жодного файлу")
def disk_empty(disk: Path) -> None:
    assert [p for p in disk.rglob("*") if p.is_file()] == []
