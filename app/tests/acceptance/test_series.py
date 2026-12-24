"""Кроки для features/series_update.feature, series_dead.feature і series_list.feature."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.remove import DownloadClicks
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.now.remove import NowClicks
from application.now.show import NowList
from application.ports.media import TitleMatch
from application.ports.searches import SearchRecord, SearchRow
from application.search.check import CHECK_TITLE
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from application.series.check import (
    SERIES_CHECK_JOB,
    SERIES_NOTIFY_JOB,
    SERIES_SCAN_JOB,
    CheckSeries,
    ScanSeries,
)
from application.series.register import RegisterSeries, StreamedSeries
from application.settings.desk import AppSettings, FixedSettings, SettingsDesk
from application.settings.schedule import ConfiguredScheduler
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.library import TorrentFile, series_entries, stream_line
from domain.works.work import Work
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.strm import FilesystemStrmLibrary
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios(
    "features/series_update.feature",
    "features/series_dead.feature",
    "features/series_list.feature",
    "features/series_status.feature",
)

BASE = "http://tv.lan:8090"
KYIV = ZoneInfo("Europe/Kyiv")
YEAR = 2024


@dataclass
class Show:
    name: str
    season: int
    url: str
    old_hash: str
    current_hash: str
    versions: int = 0


@dataclass
class World:
    shows: dict[str, Show] = field(default_factory=dict)
    times: str = "09:00,18:00"
    zone: str = "Europe/Kyiv"
    watched: str = ""  # серіал, поставлений останнім у передумові


@pytest.fixture
def world() -> World:
    return World()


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
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    path = tmp_path / "strm"
    path.mkdir()
    return path


def _files(season: int, numbers: Sequence[int], name: str) -> list[TorrentFile]:
    # id навмисно залежить від набору: у новій роздачі індекси інші.
    offset = len(numbers) * 10
    return [
        TorrentFile(offset + n, 900, f"{name}/{name}.S{season:02d}E{n:02d}.mkv")
        for n in numbers
    ]


@given(
    parsers.parse(
        'поставлено на стрім "{name}" сезон {season:d}: серії 1-{have:d} з {total:d}'
    )
)
def watched_show(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    streamer: FakeStreamer,
    catalog: FakeCatalog,
    root: Path,
    world: World,
    name: str,
    season: int,
    have: int,
    total: int,
) -> None:
    old = uuid5(NAMESPACE_URL, name).hex.ljust(40, "a")
    url = f"https://prowlarr.test/1/download?link={old}"
    release = f"{name} S{season:02d} {YEAR} 1080p WEB-DL Ukr"
    files = _files(season, range(1, have + 1), name)
    streamer.torrents[old] = f"{name} · S{season:02d} · {YEAR}"
    streamer.files_by_hash[old] = files
    streamer.topics[url] = old
    library = FilesystemStrmLibrary(str(root))
    portal.call(
        library.write,
        [
            (e.path, stream_line(BASE, old, e.file_id))
            for e in series_entries(name, YEAR, files, release)
        ],
    )
    row = SearchRow(
        title=release,
        link=f"magnet:?xt=urn:btih:{old}",
        indexer="Toloka",
        size=1,
        seeders=1,
        res="1080p",
        source="web-dl",
        hdr="SDR",
        ua=True,
        advice="",
        torrent_url=url,
    )
    record = SearchRecord(
        id=uuid5(NAMESPACE_URL, release),
        query=name,
        created_at=clock.now(),
        message_id="m0",
        rows=(row,),
    )
    # Кількість серій сезону віддає TMDB.
    catalog.episodes = total
    record = replace(record, match=TitleMatch(tmdb_id=1, kind="tv", title=name))
    register = RegisterSeries(
        uow=uow, catalog=catalog, clock=clock, settings=FixedSettings()
    )

    streamed = StreamedSeries(
        watch_id=uuid5(NAMESPACE_URL, old),
        info_hash=old,
        files=files,
        name=name,
        year=YEAR,
    )
    portal.call(register.execute, streamed, record, row)
    world.shows[name] = Show(name, season, url, old, old)
    world.watched = world.watched or name


@given(parsers.parse('перевірки серіалів о "{times}" за зоною "{zone}"'))
def configured(world: World, times: str, zone: str) -> None:
    world.times, world.zone = times, zone


def _settings(world: World) -> FixedSettings:
    return FixedSettings(
        AppSettings(
            series_times=tuple(time.fromisoformat(at) for at in world.times.split(",")),
            timezone=world.zone,
        )
    )


def _scan(
    uow: UnitOfWorkFactory, queue: PostgresJobQueue, clock: FakeClock, world: World
) -> ScanSeries:
    return ScanSeries(uow=uow, queue=queue, clock=clock, settings=_settings(world))


@pytest.fixture
def check(
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    streamer: FakeStreamer,
    media_server: FakeMediaServer,
    messenger: FakeMessenger,
    catalog: FakeCatalog,
    root: Path,
) -> CheckSeries:
    return CheckSeries(
        uow=uow,
        queue=queue,
        clock=clock,
        streamer=streamer,
        library=FilesystemStrmLibrary(str(root)),
        stream_base=BASE,
        media_server=media_server,
        messenger=messenger,
        settings=SettingsDesk(uow=uow, clock=clock),
        catalog=catalog,
    )


async def _drain(queue: PostgresJobQueue, scan: ScanSeries, check: CheckSeries) -> None:
    handlers = {
        SERIES_SCAN_JOB: scan.execute,
        SERIES_CHECK_JOB: check.execute,
        SERIES_NOTIFY_JOB: check.notify,
    }
    while (job := await queue.claim("test")) is not None:
        await handlers[job.kind](job.payload)
        await queue.complete(job.id, attempt=job.attempts)


@given("перевіряються всі серіали")
@when("перевіряються всі серіали")
def checks_all(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    check: CheckSeries,
    world: World,
) -> None:
    scan = _scan(uow, queue, clock, world)

    async def run() -> None:
        async with uow() as tx:
            watches = await tx.series.all()
        for watch in watches:
            await check.execute({"watch_id": watch.id.hex})
        await _drain(queue, scan, check)

    portal.call(run)


@when(parsers.parse('настає "{moment}" за Києвом і воркер ставить задачі за розкладом'))
def tick(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    world: World,
    moment: str,
) -> None:
    at = datetime.strptime(moment, "%Y-%m-%d %H:%M").replace(tzinfo=KYIV)
    clock.advance(at - clock.now())
    scan = _scan(uow, queue, clock, world)
    scheduler = ConfiguredScheduler(
        settings=_settings(world),
        queue=queue,
        clock=clock,
        grace=timedelta(minutes=10),
    )

    async def run() -> None:
        await scheduler.tick()
        # Виконуємо лише розклад: задачі серіалів лишаються в черзі.
        while (job := await queue.claim("test")) is not None:
            if job.kind == SERIES_SCAN_JOB:
                await scan.execute(job.payload)
            elif job.kind == SERIES_CHECK_JOB:
                break
            # Розклад з бази ставить і перевірку листа: тут вона не потрібна.
            await queue.complete(job.id, attempt=job.attempts)

    portal.call(run)


@then(parsers.re(r"в черзі (?P<count>\d+) задач\w? перевірки серіалів"))
def queued(portal: BlockingPortal, engine: AsyncEngine, count: str) -> None:
    async def read() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = 'series_check'")
            return int((await conn.execute(query)).scalar_one())

    assert portal.call(read) == int(count)


@given(parsers.parse("переглянуто серію {number:d}"))
@when(parsers.parse("переглянуто серію {number:d}"))
def viewed(streamer: FakeStreamer, world: World, number: int) -> None:
    show = world.shows[world.watched]
    current = next(h for h in streamer.torrents)
    file = next(
        f
        for f in streamer.files_by_hash[current]
        if f.path.endswith(f"E{number:02d}.mkv")
    )
    assert show.name in file.path
    streamer.marks.setdefault(current, set()).add(file.id)


def _publish(streamer: FakeStreamer, show: Show, files: list[TorrentFile]) -> None:
    show.versions += 1
    new = uuid5(NAMESPACE_URL, f"{show.name}-{show.versions}").hex.ljust(40, "b")
    streamer.files_by_hash[new] = files
    streamer.topics[show.url] = new
    show.old_hash, show.current_hash = show.current_hash, new


@given(parsers.parse('у топіку "{name}" зʼявилась нова роздача з серіями 1-{last:d}'))
def new_release(streamer: FakeStreamer, world: World, name: str, last: int) -> None:
    show = world.shows[name]
    _publish(streamer, show, _files(show.season, range(1, last + 1), name))


@given(parsers.parse('у топіку "{name}" зʼявилась роздача без номерів серій'))
def unnamed_release(streamer: FakeStreamer, world: World, name: str) -> None:
    _publish(streamer, world.shows[name], [TorrentFile(1, 900, f"{name}/finale.mkv")])


@given(parsers.parse('.torrent топіка "{name}" не віддається'))
def dead_link(streamer: FakeStreamer, world: World, name: str) -> None:
    streamer.dead_links.add(world.shows[name].url)


@given(parsers.parse('роздачу "{name}" прибрали з TorrServer'))
def removed_by_user(streamer: FakeStreamer, world: World, name: str) -> None:
    streamer.torrents.pop(world.shows[name].current_hash)


@then(parsers.parse('у TorrServer лишилась лише нова роздача "{name}"'))
def only_new(streamer: FakeStreamer, world: World, name: str) -> None:
    assert list(streamer.torrents) == [world.shows[name].current_hash]
    assert world.shows[name].current_hash in streamer.kept


@then(parsers.parse('у TorrServer лишилась лише стара роздача "{name}"'))
def only_old(streamer: FakeStreamer, world: World, name: str) -> None:
    show = world.shows[name]
    old = show.old_hash if show.versions else show.current_hash
    assert list(streamer.torrents) == [old]


@then("у TorrServer нема роздач")
def none_left(streamer: FakeStreamer) -> None:
    assert streamer.torrents == {}


@then(parsers.parse("у TorrServer є роздач: {count:d}"))
def left(streamer: FakeStreamer, count: int) -> None:
    assert len(streamer.torrents) == count


@then("нову роздачу не додавали й не прибирали")
def untouched(streamer: FakeStreamer) -> None:
    assert streamer.added == []
    assert streamer.removed == []


def _title(streamer: FakeStreamer) -> str:
    [title] = streamer.torrents.values()
    return title


@then(parsers.parse('назва роздачі "{name}" починається з "{prefix}"'))
def title_starts(streamer: FakeStreamer, name: str, prefix: str) -> None:
    assert _title(streamer).startswith(prefix + name)


@then(parsers.parse('назва роздачі "{name}" не містить "{mark}"'))
def title_without(streamer: FakeStreamer, name: str, mark: str) -> None:
    assert name in _title(streamer)
    assert mark not in _title(streamer)


@then(parsers.parse('у новій роздачі "{name}" переглянуті серії: {numbers}'))
def marks_moved(streamer: FakeStreamer, world: World, name: str, numbers: str) -> None:
    new = world.shows[name].current_hash
    paths = {f.id: f.path for f in streamer.files_by_hash[new]}
    seen = sorted(int(paths[i][-6:-4]) for i in streamer.marks.get(new, set()))
    assert seen == [int(n) for n in numbers.split(",")]


@then(
    parsers.parse('усі .strm ведуть на нову роздачу "{name}": серії {first:d}-{last:d}')
)
def strm_lead(
    streamer: FakeStreamer, world: World, root: Path, name: str, first: int, last: int
) -> None:
    show = world.shows[name]
    ids = {int(f.path[-6:-4]): f.id for f in streamer.files_by_hash[show.current_hash]}
    folder = f"shows/{name} ({YEAR})/Season {show.season:02d}"
    expected = {
        f"{folder}/{name} S{show.season:02d}E{n:02d}.strm": stream_line(
            BASE, show.current_hash, ids[n]
        )
        for n in range(first, last + 1)
    }
    found = {
        p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*.strm")
    }
    assert found == expected


@then("у теці .strm серіалу нема файлів")
def no_strm(root: Path) -> None:
    assert list(root.rglob("*.strm")) == []


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def refreshed(media_server: FakeMediaServer, count: int) -> None:
    assert media_server.refreshes == count


@then(parsers.parse('в чаті повідомлення "{body}" про "{name}"'))
def told(messenger: FakeMessenger, body: str, name: str) -> None:
    [message] = messenger.sent
    assert name in message.title
    assert message.text.startswith(body)


@then("в чаті нема повідомлень про нові серії")
def not_told(messenger: FakeMessenger) -> None:
    assert messenger.sent == []


# --- /series ---


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    streamer: FakeStreamer,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=ids,
            clock=clock,
        ),
        now_list=NowList(
            streamer=streamer,
            downloads=FakeDownloads(),
            messenger=messenger,
            queue=queue,
            clock=clock,
        ),
        watched_list=watched_parts(uow, messenger, clock, ids).listing,
        watched_notes=watched_parts(uow, messenger, clock, ids).notes,
        log_view=watched_parts(uow, messenger, clock, ids).log,
        waitlist=wait_list(uow, messenger),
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
            downloads=downloads,
            messenger=messenger,
            clock=clock,
            queue=queue,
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


@given(parsers.parse('в базі є admin "{admin}" і user "{user}"'))
def people(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    admin: str,
    user: str,
) -> None:
    entries = [
        ProvisionEntry(ChatUserId(admin), Role.ADMIN),
        ProvisionEntry(ChatUserId(user), Role.USER),
    ]
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, entries)


@given(parsers.parse('людина "{person}" пише "{message}"'))
@when(parsers.parse('людина "{person}" пише "{message}"'))
def writes(
    portal: BlockingPortal, chat: HandleChatMessage, person: str, message: str
) -> None:
    portal.call(chat.execute, ChatPerson(person), message)


@then(parsers.parse('останнє повідомлення списку містить "{fragment}"'))
def last_has(messenger: FakeMessenger, fragment: str) -> None:
    assert messenger.sent, "повідомлення нема"
    assert fragment in messenger.sent[-1].text


@then(parsers.parse('під списком кнопки "{labels}"'))
def buttons(messenger: FakeMessenger, labels: str) -> None:
    assert messenger.sent, "повідомлення нема"
    found = [b.text for row in messenger.sent[-1].buttons for b in row]
    assert found == labels.split(", ")


@then("під списком нема кнопок")
def no_buttons(messenger: FakeMessenger) -> None:
    assert messenger.sent[-1].buttons == ()


@given(parsers.parse('людина "{person}" тисне під списком "{label}"'))
@when(parsers.parse('людина "{person}" тисне під списком "{label}"'))
def presses(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    person: str,
    label: str,
) -> None:
    keyboard = next((m.buttons for m in reversed(messenger.sent) if m.buttons), ())
    found = [b for row in keyboard for b in row if b.text == label]
    assert found, f"кнопки «{label}» нема"
    data = {"action": found[0].action.value, **found[0].args}
    portal.call(clicks.execute, ChatPerson(person), data)


@when(
    parsers.parse('людина "{person}" надсилає кнопку «перестати стежити» за "{name}"')
)
def forged(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    person: str,
    name: str,
    world: World,
) -> None:
    watch = uuid5(NAMESPACE_URL, world.shows[name].old_hash).hex
    portal.call(clicks.execute, ChatPerson(person), {"action": "unwatch", "w": watch})


@then(parsers.parse('у /series є "{fragment}"'))
def series_shows(portal: BlockingPortal, uow: UnitOfWorkFactory, fragment: str) -> None:
    messenger = FakeMessenger()
    portal.call(lambda: series_list(uow, messenger).show(admin=False))
    assert messenger.sent, "списку нема"
    assert fragment in messenger.sent[-1].text


@pytest.fixture
def dropped() -> list[str]:
    """Роздачі, які перевірка прибрала, коли скінчилась."""
    return []


@given(
    parsers.parse(
        'нову роздачу "{name}" саме перевіряють, і перевірка закінчується посеред заміни'
    )
)
def being_checked(
    streamer: FakeStreamer, world: World, name: str, dropped: list[str]
) -> None:
    new = streamer.topics[world.shows[name].url]
    streamer.torrents[new] = CHECK_TITLE
    files = streamer.files
    dropped.clear()

    async def check_ends(info_hash: str, within: float) -> list[TorrentFile]:
        # Перевірка прибирає лише торент, що досі під її назвою.
        if info_hash == new and streamer.torrents.get(new) == CHECK_TITLE:
            await streamer.remove(new)
            dropped.append(new)
        return await files(info_hash, within)

    streamer.files = check_ends  # type: ignore[method-assign]


@then(parsers.parse('нова роздача "{name}" збережена в TorrServer'))
def new_kept(
    streamer: FakeStreamer, world: World, name: str, dropped: list[str]
) -> None:
    new = streamer.topics[world.shows[name].url]
    assert new in streamer.kept
    assert new in streamer.torrents
    assert not dropped, "перевірка прибрала роздачу посеред заміни"


@given(parsers.parse('у базі є твір серіалу "{name}" з id TMDB {tmdb_id:d}'))
def tv_work(
    portal: BlockingPortal, uow: UnitOfWorkFactory, name: str, tmdb_id: int
) -> None:
    async def add() -> None:
        async with uow() as tx:
            await tx.works.add(
                Work(
                    id=uuid5(NAMESPACE_URL, f"work-{name}"),
                    kind="tv",
                    title=name,
                    year=YEAR,
                    tmdb_id=tmdb_id,
                )
            )
            await tx.commit()

    portal.call(add)


@given("TVmaze каже, що серіал триває")
def tvmaze_running(catalog: FakeCatalog) -> None:
    catalog.running, catalog.down = True, False


@given("TVmaze каже, що серіал завершений")
def tvmaze_ended(catalog: FakeCatalog) -> None:
    catalog.running, catalog.down = False, False


@given("TVmaze не знає серіал")
def tvmaze_unknown(catalog: FakeCatalog) -> None:
    catalog.running, catalog.down = None, False


@given("TVmaze не відповідає")
def tvmaze_down(catalog: FakeCatalog) -> None:
    catalog.down = True


def _running(portal: BlockingPortal, uow: UnitOfWorkFactory, name: str) -> bool | None:
    async def read() -> bool | None:
        async with uow() as tx:
            works = [w for w in await tx.wall.works() if w.title == name]
        assert len(works) == 1, works
        return works[0].running

    return portal.call(read)


@then(parsers.parse('твір "{name}" ще виходить'))
def still_airing(portal: BlockingPortal, uow: UnitOfWorkFactory, name: str) -> None:
    assert _running(portal, uow, name) is True


@then(parsers.parse('твір "{name}" не має позначки «ще виходить»'))
def not_airing(portal: BlockingPortal, uow: UnitOfWorkFactory, name: str) -> None:
    assert _running(portal, uow, name) is False
