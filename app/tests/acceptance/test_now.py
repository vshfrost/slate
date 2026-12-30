"""Кроки для features/now_list, now_refresh, now_download_remove і now_cards."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.remove import (
    DOWNLOAD_REMOVE_JOB,
    DownloadClicks,
    RemoveDownload,
)
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.jobs.processor import JobHandler
from application.library_refresh import LIBRARY_REFRESH_JOB, RefreshLibraries
from application.now.remove import NowClicks
from application.now.show import NOW_REFRESH_JOB, NOW_WATCH_JOB, NowList
from application.ports.job_queue import Job, JsonValue
from application.ports.library import MediaServerUnavailable
from application.ports.messenger import (
    Button,
    CardBlock,
    OutgoingMessage,
)
from application.ports.remux import Remux
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from domain.identity.access import Action
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.download_problem import TorrentState
from domain.releases.remux import RemuxState
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.downloads import FilesystemDownloadsFolder
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.now_view import (
    NBSP,
    card_buttons,
    card_of,
    cells,
    current,
    everything,
    paragraphs,
    plain,
)
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer, info_hash_of
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios(
    "features/now_list.feature",
    "features/now_refresh.feature",
    "features/now_download_remove.feature",
    "features/now_cards.feature",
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


@when(parsers.parse('стрім "{name}" зник із TorrServer'))
def stream_gone(streamer: FakeStreamer, name: str) -> None:
    del streamer.torrents[info_hash_of(name)]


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


def _set(downloads: FakeDownloads, name: str, **changes: Any) -> None:
    key = info_hash_of(name)
    downloads.items[key] = replace(downloads.items[key], **changes)


@given(parsers.parse('qBittorrent повідомив про помилку торента "{name}"'))
def qbit_error(downloads: FakeDownloads, name: str) -> None:
    _set(downloads, name, state=TorrentState.ERROR)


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


def _last_card(messenger: FakeMessenger) -> tuple[str, tuple[CardBlock, ...]]:
    return _last(messenger).title, card_of(_last(messenger))


@then(parsers.parse('відповідь містить "{fragment}"'))
def contains(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in plain(_last(messenger).text)


@then(parsers.parse('відповідь не містить "{fragment}"'))
def lacks(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in plain(_last(messenger).text)


@then(
    parsers.re(
        r'заголовок (?:списку|картки|останнього повідомлення) "(?P<title>[^"]+)"$'
    )
)
def card_title(messenger: FakeMessenger, title: str) -> None:
    assert _last_card(messenger)[0] == title


def _quoted_list(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split('", "')]


@then(parsers.re(r"абзаци (?:списку|картки): (?P<texts>.+)$"))
def paragraphs_are(messenger: FakeMessenger, texts: str) -> None:
    shown = [plain(text) for text in paragraphs(_last_card(messenger)[1])]
    assert shown == _quoted_list(texts)


@then(parsers.parse('останній абзац списку "{text}"'))
def last_paragraph(messenger: FakeMessenger, text: str) -> None:
    assert plain(paragraphs(_last_card(messenger)[1])[-1]) == text


@then(
    parsers.parse(
        'в блоці "{heading}" клітинка {number:d}: "{label}" з описом "{note}"'
    )
)
def cell_is(
    messenger: FakeMessenger, heading: str, number: int, label: str, note: str
) -> None:
    found = cells(_last_card(messenger)[1], heading)
    assert len(found) >= number, f"клітинки {number} у блоці «{heading}» нема"
    assert (plain(found[number - 1].text), plain(found[number - 1].note)) == (
        label,
        note,
    )


@then(parsers.parse('в блоці "{heading}" {count:d} клітинок'))
def cell_count(messenger: FakeMessenger, heading: str, count: int) -> None:
    assert len(cells(_last_card(messenger)[1], heading)) == count


@then(parsers.parse('блоку "{heading}" нема'))
def no_block(messenger: FakeMessenger, heading: str) -> None:
    assert heading not in paragraphs(_last_card(messenger)[1])


@then("у списку нема кнопок")
def list_has_no_buttons(messenger: FakeMessenger) -> None:
    assert card_buttons(_last_card(messenger)[1]) == []
    assert _last(messenger).buttons == ()


@then(parsers.parse('у списку нема "{fragment}"'))
def list_lacks(messenger: FakeMessenger, fragment: str) -> None:
    title, card = _last_card(messenger)
    assert fragment not in everything(title, card)
    assert fragment not in plain(_last(messenger).text)


@then(
    parsers.parse(
        'в описі клітинки {number:d} блоку "{heading}" "{pair}" не розривається'
    )
)
def note_keeps_pair(
    messenger: FakeMessenger, number: int, heading: str, pair: str
) -> None:
    note = cells(_last_card(messenger)[1], heading)[number - 1].note
    assert pair.replace(" ", NBSP) in note, repr(note)


def _paging(messenger: FakeMessenger) -> list[str]:
    return [
        b.text for b in card_buttons(_last_card(messenger)[1]) if b.action is Action.NOW
    ]


@then("кнопки гортання відсутні")
def no_paging(messenger: FakeMessenger) -> None:
    assert _paging(messenger) == []


@then(parsers.re(r"кнопки гортання: (?P<labels>.+)$"))
def paging(messenger: FakeMessenger, labels: str) -> None:
    assert _paging(messenger) == _quoted_list(labels)


@then(parsers.re(r"кнопки картки: (?P<labels>.+)$"))
def card_buttons_are(messenger: FakeMessenger, labels: str) -> None:
    shown = [b.text for b in card_buttons(_last_card(messenger)[1])]
    assert shown == _quoted_list(labels)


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


@then(parsers.parse('повідомлення {number:d} показує "{fragment}"'))
def message_shows(messenger: FakeMessenger, number: int, fragment: str) -> None:
    title, card = current(messenger, number)
    assert fragment in everything(title, card)


@then(
    parsers.parse('повідомлення {number:d} має в блоці "{heading}" клітинку "{label}"')
)
def message_has_cell(
    messenger: FakeMessenger, number: int, heading: str, label: str
) -> None:
    card = current(messenger, number)[1]
    assert [plain(b.text) for b in cells(card, heading)] == [label]


@then(parsers.parse('повідомлення {number:d} без блоку "{heading}"'))
def message_lacks_block(messenger: FakeMessenger, number: int, heading: str) -> None:
    assert heading not in paragraphs(current(messenger, number)[1])


@then(parsers.parse("повідомлення {number:d} без кнопок"))
def message_without_buttons(messenger: FakeMessenger, number: int) -> None:
    assert card_buttons(current(messenger, number)[1]) == []


@then(parsers.parse("повідомлення {number:d} не редагували"))
def not_edited(messenger: FakeMessenger, number: int) -> None:
    assert len(messenger.sent) >= number
    assert [s.id for s, _ in messenger.edits if s.id == f"m{number}"] == []


@given("повідомлення /now старого вигляду")
def old_now(
    portal: BlockingPortal,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    """Список зі старими кнопками й задачею оновлення без ознаки нового вигляду."""

    async def send() -> None:
        sent = await messenger.send(
            OutgoingMessage(title="📺 Зараз", text="1. ⬇️ Heat", local=True)
        )
        payload: dict[str, JsonValue] = {
            "message_id": sent.id,
            "step": 1,
            "page": 1,
            "shown": "old",
        }
        await queue.enqueue(
            NOW_WATCH_JOB,
            payload,
            unique_key=f"now:{sent.id}:1",
            run_at=clock.now() + timedelta(seconds=10),
        )

    portal.call(send)


@when(parsers.parse('людина тисне кнопку старого /now "{action}" для "{name}"'))
def presses_old(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    clock: FakeClock,
    action: str,
    name: str,
) -> None:
    """Дані кнопки, надісланої до нового вигляду: без ознаки версії."""
    data = {
        "action": action,
        "h": info_hash_of(name),
        "p": 1,
        "files": 1,
        "until": int(clock.now().timestamp()) + 600,
    }
    portal.call(clicks.execute, ChatPerson("1002"), data)


@given(
    parsers.parse(
        '"{name}" качається {speed:d} МБ/с, ще {eta:d} с, з початку {start:d}%'
    )
)
def with_speed(
    downloads: FakeDownloads, name: str, speed: int, eta: int, start: int
) -> None:
    _set(downloads, name, speed=speed * 1024**2, eta=eta)
    downloads.from_start[info_hash_of(name)] = start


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
    assert fragment in plain(messenger.sent[-1].text)


@then(parsers.re(r"кнопки останнього повідомлення: (?P<labels>.+)$"))
def last_buttons(messenger: FakeMessenger, labels: str) -> None:
    buttons = [b.text for row in messenger.sent[-1].buttons for b in row]
    assert buttons == _quoted_list(labels)


@then(parsers.re(r"торенти на стрімі: (?P<names>.+)$"))
def torrents_left(streamer: FakeStreamer, names: str) -> None:
    assert sorted(streamer.torrents.values()) == sorted(_quoted_list(names))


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


@pytest.fixture
def media_server() -> FakeMediaServer:
    return FakeMediaServer()


@pytest.fixture
def disk(tmp_path: Path) -> Path:
    """Тека скачувань, як її бачить worker; `media` поруч — фільми людини."""
    root = tmp_path / "downloads"
    for folder in (root / "movies", root / "shows", tmp_path / "media" / "movies"):
        folder.mkdir(parents=True)
    return root


@given("Jellyfin недоступний")
def jellyfin_down(media_server: FakeMediaServer) -> None:
    media_server.down = True


@when("Jellyfin знову відповідає")
def jellyfin_back(media_server: FakeMediaServer) -> None:
    media_server.down = False


def _pending(portal: BlockingPortal, engine: AsyncEngine, kind: str) -> list[object]:
    async def read() -> list[object]:
        async with engine.connect() as conn:
            query = text(
                "SELECT run_at FROM jobs WHERE kind = :kind AND state = 'queued'"
            )
            return [row[0] for row in await conn.execute(query, {"kind": kind})]

    return portal.call(read)


def _claim(portal: BlockingPortal, queue: PostgresJobQueue, kind: str) -> Job:
    """Бере задачу потрібного виду; оновлення `/now`, що стоять перед нею, закриває."""
    while True:
        job = portal.call(queue.claim, "test")
        assert job is not None, f"задачі {kind} нема"
        if job.kind == kind:
            return job

        async def skip(skipped: Job = job) -> None:
            await queue.complete(skipped.id, attempt=skipped.attempts)

        portal.call(skip)


def _run_due(
    portal: BlockingPortal, queue: PostgresJobQueue, kind: str, handler: JobHandler
) -> None:
    job = _claim(portal, queue, kind)
    portal.call(handler, job.payload)

    async def done() -> None:
        await queue.complete(job.id, attempt=job.attempts)

    portal.call(done)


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


@then("задачі видалення скачаного нема")
def no_removal_job(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _pending(portal, engine, DOWNLOAD_REMOVE_JOB) == []


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def reread(media_server: FakeMediaServer, count: int) -> None:
    assert media_server.refreshes == count


@then(parsers.parse('у тому самому повідомленні про видалення "{fragment}"'))
def removal_says(messenger: FakeMessenger, fragment: str) -> None:
    assert messenger.edits, "редагування нема"
    sent, change = messenger.edits[-1]
    assert sent.id == f"m{len(messenger.sent)}"
    assert fragment in (change.text or "")


@then(parsers.parse('у повідомленні про видалення нема "{fragment}"'))
def removal_silent(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in (messenger.edits[-1][1].text or "")


@given(parsers.parse('у теці скачувань є "{path}" роздачі "{name}"'))
def on_disk(downloads: FakeDownloads, disk: Path, path: str, name: str) -> None:
    target = disk / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"video")
    downloads.files.setdefault(info_hash_of(name), []).append(target)


@then(parsers.re(r"у теці скачувань лише файли: (?P<paths>.+)$"))
def disk_files(disk: Path, paths: str) -> None:
    found = [p.relative_to(disk).as_posix() for p in disk.rglob("*") if p.is_file()]
    assert sorted(found) == sorted(_quoted_list(paths))


@then("у теці скачувань нема жодного файлу")
def disk_empty(disk: Path) -> None:
    assert [p for p in disk.rglob("*") if p.is_file()] == []


@then("у фільмах людини нічого не зʼявилось")
def human_untouched(disk: Path) -> None:
    assert [p for p in (disk.parent / "media").rglob("*") if p.is_file()] == []


@then(parsers.parse("повтор оновлення Jellyfin заплановано через {seconds:d} секунд"))
def retry_planned(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, seconds: int
) -> None:
    expected = [clock.now() + timedelta(seconds=seconds)]
    assert _pending(portal, engine, LIBRARY_REFRESH_JOB) == expected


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
    job = _claim(portal, queue, LIBRARY_REFRESH_JOB)
    with pytest.raises(MediaServerUnavailable):
        portal.call(RefreshLibraries(media_server=media_server).execute, job.payload)


@when("qBittorrent зник")
def qbittorrent_down(downloads: FakeDownloads) -> None:
    downloads.down = True
