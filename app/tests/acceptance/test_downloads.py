"""Кроки для features/download_ready.feature і download_gone.feature."""

from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pydantic import SecretStr
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat import replies
from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.remove import DownloadClicks
from application.download.watch import READY_JOB, WatchDownload, ready_payload
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.jobs.processor import JobHandler
from application.now.remove import NowClicks
from application.now.show import NowList
from application.ports.job_queue import JsonValue
from application.ports.messenger import NoticeKind
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from bootstrap.container import build_container
from bootstrap.settings import Settings
from bootstrap.worker import job_handlers
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.download_problem import TorrentState
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios(
    "features/download_ready.feature",
    "features/download_gone.feature",
    "features/download_problem.feature",
)

GB = 1024**3
OLD_REFRESH_JOB = "downloads_refresh"  # задача списку, якого вже нема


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
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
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
    downloads: FakeDownloads,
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
            queue=queue, downloads=downloads, messenger=messenger, clock=clock
        ),
        now_clicks=NowClicks(
            streamer=streamer,
            messenger=messenger,
            queue=queue,
            clock=clock,
            listing=NowList(
                streamer=streamer,
                downloads=downloads,
                messenger=messenger,
                queue=queue,
                clock=clock,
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


def _set(downloads: FakeDownloads, name: str, **changes: Any) -> None:
    downloads.items[name] = replace(downloads.items[name], **changes)


@given(parsers.parse('qBittorrent повідомив про помилку торента "{name}"'))
@when(parsers.parse('qBittorrent повідомив про помилку торента "{name}"'))
def qbit_error(downloads: FakeDownloads, name: str) -> None:
    _set(downloads, name, state=TorrentState.ERROR, speed=0)


@given(parsers.parse('файли "{name}" зникли з диска'))
def files_gone(downloads: FakeDownloads, name: str) -> None:
    _set(downloads, name, state=TorrentState.MISSING_FILES)


@given(parsers.parse('"{name}" без даних {seconds:d} с'))
def idle_for(downloads: FakeDownloads, name: str, seconds: int) -> None:
    _set(downloads, name, speed=0, idle_seconds=seconds)


@given(parsers.parse('"{name}" у стані qBittorrent "{state}" без даних {seconds:d} с'))
def idle_in_state(
    downloads: FakeDownloads, name: str, state: str, seconds: int
) -> None:
    _set(downloads, name, state=TorrentState(state), speed=0, idle_seconds=seconds)


@given("qBittorrent недоступний")
@when("qBittorrent недоступний")
def qbit_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@when("qBittorrent знову відповідає")
def qbit_up(downloads: FakeDownloads) -> None:
    downloads.down = False


@given("Jellyfin недоступний")
def jellyfin_down(media_server: FakeMediaServer) -> None:
    media_server.down = True


@when("людина відкриває /downloads")
def opens(portal: BlockingPortal, chat: HandleChatMessage) -> None:
    portal.call(chat.execute, ChatPerson("1002"), "/downloads")


def _pending(portal: BlockingPortal, engine: AsyncEngine, kind: str) -> list[object]:
    async def read() -> list[object]:
        async with engine.connect() as conn:
            query = text(
                "SELECT run_at FROM jobs WHERE kind = :kind AND state = 'queued'"
            )
            return [row[0] for row in await conn.execute(query, {"kind": kind})]

    return portal.call(read)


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
    uow: UnitOfWorkFactory,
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
        viewing=uow,
    )
    _run_due(portal, queue, READY_JOB, watch.execute)


@then("про готовність не повідомляли")
def not_told(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger
) -> None:
    assert messenger.sent == []


@then(parsers.parse('єдине повідомлення — сповіщення "{title}" з текстом "{body}"'))
def told_failure(messenger: FakeMessenger, title: str, body: str) -> None:
    assert [(m.title, m.text, m.notice) for m in messenger.sent] == [
        (title, body.replace("\\n", "\n"), NoticeKind.DOWNLOAD_FAILED)
    ]


@then(parsers.parse("надіслано сповіщень про зупинку: {count:d}"))
def failures_told(messenger: FakeMessenger, count: int) -> None:
    found = [m for m in messenger.sent if m.notice is NoticeKind.DOWNLOAD_FAILED]
    assert len(found) == count


@then(parsers.parse('останнє повідомлення "{title}" з текстом "{body}"'))
def told_last(messenger: FakeMessenger, title: str, body: str) -> None:
    assert (messenger.sent[-1].title, messenger.sent[-1].text) == (title, body)


@then("перевірку готовності заплановано")
def watch_planned(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert len(_pending(portal, engine, READY_JOB)) == 1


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


@then("відповідь така сама, як на невідому команду")
def unknown_reply(messenger: FakeMessenger) -> None:
    unknown = replies.unknown_command()
    assert [(m.title, m.text) for m in messenger.sent] == [
        (unknown.title, unknown.text)
    ]


@then("оновлення старого списку не заплановано")
def no_old_refresh(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _pending(portal, engine, OLD_REFRESH_JOB) == []


@when(parsers.parse('людина тисне стару кнопку "{action}" для "{name}"'))
def presses_old_button(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    clock: FakeClock,
    action: str,
    name: str,
) -> None:
    # Дані кнопок списку `/downloads`: без позначки сторінки `/now` (`p`).
    data: dict[str, object] = {"action": action}
    if action != "downloads":
        data["h"] = name
    if action in ("remove", "remove_yes"):
        data["files"] = 1
    if action == "remove_yes":
        data["until"] = int(clock.now().timestamp()) + 600
    portal.call(clicks.execute, ChatPerson("1002"), data)


@then("відповідь радить відкрити /now")
def advises_now(messenger: FakeMessenger) -> None:
    assert len(messenger.sent) == 1
    assert "/now" in messenger.sent[0].text
    assert messenger.sent[0].buttons == ()


@then("відповідь каже, що кнопка вже не працює")
def button_gone(messenger: FakeMessenger) -> None:
    unknown = replies.unknown_action()
    assert [(m.title, m.text) for m in messenger.sent] == [
        (unknown.title, unknown.text)
    ]


@then("нічого не прибрано")
def nothing_removed(downloads: FakeDownloads) -> None:
    assert downloads.removed == []


@given("у черзі задача оновлення старого списку /downloads")
def old_refresh_queued(portal: BlockingPortal, queue: PostgresJobQueue) -> None:
    payload: dict[str, JsonValue] = {
        "message_id": "m1",
        "step": 3,
        "shown": "1. Dune · 45%",
    }
    portal.call(queue.enqueue, OLD_REFRESH_JOB, payload)


@when("воркер бере задачу оновлення старого списку")
def runs_old_refresh(
    portal: BlockingPortal, engine: AsyncEngine, queue: PostgresJobQueue
) -> None:
    container = build_container(
        Settings(
            environment="test",
            database_url=SecretStr(engine.url.render_as_string(hide_password=False)),
        )
    )
    try:
        job = portal.call(queue.claim, "test")
        assert job is not None
        assert job.kind == OLD_REFRESH_JOB
        handler = job_handlers(container)[OLD_REFRESH_JOB]
        portal.call(handler, job.payload)

        async def done() -> None:
            await queue.complete(job.id, attempt=job.attempts)

        portal.call(done)
    finally:
        portal.call(container.engine.dispose)


@then("задача оновлення старого списку виконана без помилки")
def old_refresh_done(portal: BlockingPortal, engine: AsyncEngine) -> None:
    async def states() -> list[str]:
        async with engine.connect() as conn:
            query = text("SELECT state FROM jobs WHERE kind = :kind")
            rows = await conn.execute(query, {"kind": OLD_REFRESH_JOB})
            return [str(row[0]) for row in rows]

    assert portal.call(states) == ["succeeded"]


@then("нових задач не поставлено")
def no_new_jobs(portal: BlockingPortal, engine: AsyncEngine) -> None:
    async def queued() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE state = 'queued'")
            return int(await conn.scalar(query) or 0)

    assert portal.call(queued) == 0
