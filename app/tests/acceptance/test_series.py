"""Кроки для features/series_update.feature, series_dead.feature і series_list.feature."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, time, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5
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
from application.ports.messenger import EventDetails, OutgoingMessage
from application.ports.searches import SearchRecord, SearchRow
from application.ports.torrents import TorrentsUnavailable
from application.ports.viewing import JournalCard, SeasonProgress, View
from application.ports.wall import WallSeries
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
from application.series.follow import FollowSeries
from application.series.register import RegisterSeries, StreamedSeries
from application.series.stale import SERIES_ASK_JOB, StaleQuestion
from application.settings.desk import AppSettings, FixedSettings, SettingsDesk
from application.settings.schedule import ConfiguredScheduler
from domain.identity.channel import Channel
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.file_facts import FileFacts, VideoFacts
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
from tests.support.series import series_list, stale_question
from tests.support.torrents import FakeDownloads, FakeProbe, FakeStreamer
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts

scenarios(
    "features/series_update.feature",
    "features/series_dead.feature",
    "features/series_list.feature",
    "features/series_release_link.feature",
    "features/series_release_probe.feature",
    "features/series_status.feature",
    "features/series_follow.feature",
    "features/series_follow_held.feature",
    "features/series_stale.feature",
    "features/series_stale_answers.feature",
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
    again: dict[str, tuple[str, str]] = field(
        default_factory=dict
    )  # hash і лінк нового стріму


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
def probe() -> FakeProbe:
    return FakeProbe()


@pytest.fixture
def downloads() -> FakeDownloads:
    return FakeDownloads()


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
    parsers.re(
        r'поставлено на стрім "(?P<name>[^"]+)" сезон (?P<season>\d+): '
        r"серії 1-(?P<have>\d+) з (?P<total>\d+)"
        r"(?P<magnet> за magnet)?(?P<journal>, у журналі вже є додавання)?"
    ),
    converters={"season": int, "have": int, "total": int},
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
    magnet: str | None,
    journal: str | None,
) -> None:
    old = uuid5(NAMESPACE_URL, name).hex.ljust(40, "a")
    url = f"https://prowlarr.test/1/download?link={old}"
    world.shows[name] = Show(name, season, url, old, old)
    world.watched = world.watched or name
    if journal:
        _add_journal(portal, uow, world, name)
    _stream(
        portal, uow, clock, streamer, catalog, root,
        name=name, season=season, have=have, total=total, info_hash=old, url=url,
        updatable=not magnet,
    )  # fmt: skip


def _stream(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    streamer: FakeStreamer,
    catalog: FakeCatalog,
    root: Path,
    *,
    name: str,
    season: int,
    have: int,
    total: int,
    info_hash: str,
    url: str,
    updatable: bool,
) -> None:
    release = f"{name} S{season:02d} {YEAR} 1080p WEB-DL Ukr"
    files = _files(season, range(1, have + 1), name)
    streamer.torrents[info_hash] = f"{name} · S{season:02d} · {YEAR}"
    streamer.files_by_hash[info_hash] = files
    streamer.topics[url] = info_hash
    library = FilesystemStrmLibrary(str(root))
    portal.call(
        library.write,
        [
            (e.path, stream_line(BASE, info_hash, e.file_id))
            for e in series_entries(name, YEAR, files, release)
        ],
    )
    row = SearchRow(
        title=release,
        link=f"magnet:?xt=urn:btih:{info_hash}",
        indexer="Toloka",
        size=1,
        seeders=1,
        res="1080p",
        source="web-dl",
        hdr="SDR",
        ua=True,
        advice="",
        torrent_url=url if updatable else "",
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
        watch_id=uuid5(NAMESPACE_URL, info_hash),
        info_hash=info_hash,
        files=files,
        name=name,
        year=YEAR,
    )
    portal.call(register.execute, streamed, record, row)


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
    probe: FakeProbe,
    downloads: FakeDownloads,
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
        probe=probe,
        downloads=downloads,
    )


@pytest.fixture
def stale(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    streamer: FakeStreamer,
    clock: FakeClock,
) -> StaleQuestion:
    return stale_question(uow, messenger, streamer, clock)


async def _drain(
    queue: PostgresJobQueue, scan: ScanSeries, check: CheckSeries, stale: StaleQuestion
) -> None:
    handlers = {
        SERIES_SCAN_JOB: scan.execute,
        SERIES_CHECK_JOB: check.execute,
        SERIES_NOTIFY_JOB: check.notify,
        SERIES_ASK_JOB: stale.ask,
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
    stale: StaleQuestion,
    world: World,
) -> None:
    scan = _scan(uow, queue, clock, world)

    async def run() -> None:
        async with uow() as tx:
            watches = await tx.series.all()
        for watch in watches:
            await check.execute({"watch_id": watch.id.hex})
        await _drain(queue, scan, check, stale)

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


@given(
    parsers.parse('у топіку "{name}" зʼявилась нова роздача з номерами серій {numbers}')
)
def new_release_numbers(
    streamer: FakeStreamer, world: World, name: str, numbers: str
) -> None:
    show = world.shows[name]
    listed = [int(n) for n in numbers.split(",")]
    _publish(streamer, show, _files(show.season, listed, name))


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


@then(
    parsers.parse(
        'у події про нові серії "{name}": сезон {season:d}, серії {numbers} і нова роздача'
    )
)
def event_details(
    messenger: FakeMessenger, world: World, name: str, season: int, numbers: str
) -> None:
    [message] = messenger.sent
    assert name in message.title
    assert message.details == EventDetails(
        season=season,
        episodes=tuple(int(n) for n in numbers.split(",")),
        release=world.shows[name].current_hash,
    )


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
    stale: StaleQuestion,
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
        series_stale=stale,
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


_QUESTION = "Стежити далі"


def _questions(messenger: FakeMessenger) -> list[OutgoingMessage]:
    return [
        m
        for m in messenger.sent
        if m.buttons and m.buttons[0] and m.buttons[0][0].text == _QUESTION
    ]


@then(parsers.parse("питань про застарілий серіал: {count:d}"))
def question_count(messenger: FakeMessenger, count: int) -> None:
    assert len(_questions(messenger)) == count


@then(parsers.parse('є питання про "{name}" з кнопками "{labels}"'))
def question_buttons(messenger: FakeMessenger, name: str, labels: str) -> None:
    [question] = _questions(messenger)
    assert name in question.title
    assert [b.text for row in question.buttons for b in row] == labels.split(", ")


@then(parsers.parse("у теці .strm серіалу є файли: {count:d}"))
def strm_count(root: Path, count: int) -> None:
    assert len(list(root.rglob("*.strm"))) == count


@given(parsers.parse('запис "{name}" вже стояв з ❗ понад 30 діб'))
def long_dead(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, name: str
) -> None:
    """Запис часів, коли через 30 діб з ❗ роздачу видаляли: питання про нього ще не ставили."""

    async def old() -> None:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE series_watches SET changed_at = :changed, dead_at = :dead "
                    "WHERE name = :name"
                ),
                {
                    "changed": clock.now() - timedelta(days=61),
                    "dead": clock.now() - timedelta(days=31),
                    "name": name,
                },
            )

    portal.call(old)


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


ADDED_AT = datetime(2026, 1, 1, 9, 0, tzinfo=KYIV)


def _view_id(world: World, name: str) -> UUID:
    # Запис журналу має той самий id, що й стеження: його ставить стрім.
    return uuid5(NAMESPACE_URL, world.shows[name].old_hash)


def _work_id(name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"work-{name}")


def _add_journal(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    name: str,
    *,
    role: str = "admin",
    quality: str = "1080p WEB-DL",
    tracker: str = "Toloka",
    channel: str = "telegram",
    downloaded: bool = False,
    progress: SeasonProgress | None = None,
) -> None:
    async def add() -> None:
        await ProvisionUsers(uow=uow, ids=SequentialIds(start=10)).execute(
            [ProvisionEntry(ChatUserId("5001"), Role(role))]
        )
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId("5001"))
            assert user is not None
            await tx.works.add(
                Work(
                    id=_work_id(name),
                    kind="tv",
                    title=name,
                    year=YEAR,
                    tmdb_id=1,
                )
            )
            await tx.viewing.add_view(
                View(
                    id=_view_id(world, name),
                    user_id=user.id,
                    title=name,
                    quality=quality,
                    tracker=tracker,
                    info_hash=world.shows[name].old_hash,
                    watched_at=ADDED_AT,
                    downloaded=downloaded,
                    series=True,
                    work_id=_work_id(name),
                    season=None if downloaded else world.shows[name].season,
                    channel=Channel(channel),
                    progress=progress,
                    file=FileFacts(
                        duration=2700.0,
                        video=VideoFacts(codec="h264", width=1920, height=1080),
                    ),
                )
            )
            await tx.commit()

    portal.call(add)


@given(
    parsers.parse(
        'в журналі є додавання "{name}" від {role}: "{quality}", трекер "{tracker}", '
        'звідки "{channel}", файл H.264 1080p'
    )
)
def journal_entry(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    name: str,
    role: str,
    quality: str,
    tracker: str,
    channel: str,
) -> None:
    _add_journal(
        portal, uow, world, name,
        role=role, quality=quality, tracker=tracker, channel=channel,
    )  # fmt: skip


@given("ffprobe не читає файли")
def probe_down(probe: FakeProbe) -> None:
    probe.failing = True


@given(parsers.parse('файл нової роздачі "{name}" без відео'))
def no_video(probe: FakeProbe, streamer: FakeStreamer, world: World, name: str) -> None:
    probe.no_video.add(streamer.topics[world.shows[name].url])


@given(parsers.parse('TorrServer не прибирає стару роздачу "{name}"'))
def keeps_old(streamer: FakeStreamer) -> None:
    streamer.remove_fails = True


@when("перевірка серіалів падає посеред оновлення і запускається знову")
def restarted(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    check: CheckSeries,
    streamer: FakeStreamer,
) -> None:
    async def run() -> None:
        async with uow() as tx:
            watches = await tx.series.all()
        with pytest.raises(TorrentsUnavailable):
            await check.execute({"watch_id": watches[0].id.hex})
        streamer.remove_fails = False
        await check.execute({"watch_id": watches[0].id.hex})

    portal.call(run)


def _card(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str
) -> JournalCard:
    async def read() -> JournalCard | None:
        async with uow() as tx:
            return await tx.viewing.journal_card(_view_id(world, name))

    card = portal.call(read)
    assert card is not None
    return card


def _active(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str
) -> set[str]:
    async def read() -> set[str]:
        async with uow() as tx:
            return await tx.viewing.active_stream_hashes(
                work_id=_work_id(name), season=world.shows[name].season
            )

    return portal.call(read)


def _views(portal: BlockingPortal, uow: UnitOfWorkFactory) -> int:
    async def count() -> int:
        async with uow() as tx:
            return len(await tx.viewing.journal(limit=100, offset=0))

    return portal.call(count)


@then(
    parsers.parse(
        'у журналі одна роздача "{name}" з якістю "{quality}", трекером "{tracker}" '
        "і hash нової роздачі"
    )
)
def one_release(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    world: World,
    name: str,
    quality: str,
    tracker: str,
) -> None:
    card = _card(portal, uow, world, name)
    assert _views(portal, uow) == 1
    assert (card.quality, card.tracker) == (quality, tracker)
    assert card.info_hash == streamer.topics[world.shows[name].url]
    assert not card.replaced


@then(parsers.parse('серед активних стрімів "{name}" лише нова роздача'))
def only_new_active(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    world: World,
    name: str,
) -> None:
    new = streamer.topics[world.shows[name].url]
    assert _active(portal, uow, world, name) == {new}


@then(parsers.parse('серед активних стрімів "{name}" лише стара роздача'))
def only_old_active(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str
) -> None:
    assert _active(portal, uow, world, name) == {world.shows[name].old_hash}


@then(parsers.parse('журнал досі каже: додав {role}, "{moment}", звідки "{channel}"'))
def author_kept(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    role: str,
    moment: str,
    channel: str,
) -> None:
    card = _card(portal, uow, world, world.watched)
    assert card.role == role
    assert card.watched_at == datetime.fromisoformat(moment).replace(tzinfo=KYIV)
    assert card.channel == Channel(channel)


@then(parsers.parse('у журналі файл роздачі "{name}": {codec} {width:d}x{height:d}'))
def file_read(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    name: str,
    codec: str,
    width: int,
    height: int,
) -> None:
    card = _card(portal, uow, world, name)
    assert card.file is not None
    assert card.file.video == VideoFacts(
        codec=codec,
        width=width,
        height=height,
        hdr="HDR10",
        frame_rate=23.976,
        bitrate=15_000_000,
    )


@then(parsers.parse('у журналі дані файлу роздачі "{name}" невідомі'))
def file_unknown(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str
) -> None:
    assert _card(portal, uow, world, name).file is None


@then(
    parsers.parse(
        'журнал досі показує стару роздачу "{name}" з файлом {codec} {width:d}x{height:d}'
    )
)
def old_kept(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    name: str,
    codec: str,
    width: int,
    height: int,
) -> None:
    card = _card(portal, uow, world, name)
    assert card.info_hash == world.shows[name].old_hash
    assert card.file == FileFacts(
        duration=2700.0, video=VideoFacts(codec=codec, width=width, height=height)
    )


# --- стеження: вимкнути, увімкнути, заміна, скачаний сезон ---


@given(parsers.parse('стеження за "{name}" вимкнено'))
def disabled(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    world: World,
    name: str,
) -> None:
    follow = FollowSeries(uow=uow, clock=clock)
    portal.call(follow.disable, world.shows[name].current_hash)


@given(parsers.parse('стеження за "{name}" ввімкнено'))
def enabled(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    world: World,
    name: str,
) -> None:
    follow = FollowSeries(uow=uow, clock=clock)
    portal.call(follow.enable, world.shows[name].current_hash)


@then(parsers.parse('стеження за "{name}" лишилось вимкненим'))
def stays_disabled(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str
) -> None:
    async def read() -> list[bool]:
        async with uow() as tx:
            show = world.shows[name]
            # Нова роздача в топіку: стеження лишилось на тій, за якою його вимкнули.
            found = await tx.wall.series(
                [show.old_hash if show.versions else show.current_hash]
            )
            return [w.enabled for w in found]

    assert portal.call(read) == [False]


@then(parsers.parse('у /series нема "{fragment}"'))
def series_hides(portal: BlockingPortal, uow: UnitOfWorkFactory, fragment: str) -> None:
    messenger = FakeMessenger()
    portal.call(lambda: series_list(uow, messenger).show(admin=False))
    assert messenger.sent, "списку нема"
    assert fragment not in messenger.sent[-1].text


@then(
    parsers.parse(
        'усі .strm ведуть на стару роздачу "{name}": серії {first:d}-{last:d}'
    )
)
def strm_lead_old(
    streamer: FakeStreamer,
    world: World,
    root: Path,
    name: str,
    first: int,
    last: int,
) -> None:
    show = world.shows[name]
    old = show.old_hash if show.versions else show.current_hash
    ids = {int(f.path[-6:-4]): f.id for f in streamer.files_by_hash[old]}
    folder = f"shows/{name} ({YEAR})/Season {show.season:02d}"
    expected = {
        f"{folder}/{name} S{show.season:02d}E{n:02d}.strm": stream_line(
            BASE, old, ids[n]
        )
        for n in range(first, last + 1)
    }
    found = {
        p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*.strm")
    }
    assert found == expected


@then(
    parsers.re(
        r'у журналі "(?P<name>[^"]+)": сезон (?P<season>\d+), є (?P<have>\d+) з '
        r'(?P<total>\d+) серій, (?P<what>посилання оновлюване|причина "[a-z_]+")'
    ),
    converters={"season": int, "have": int, "total": int},
)
def journal_progress(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    name: str,
    season: int,
    have: int,
    total: int,
    what: str,
) -> None:
    show = world.shows[name]

    async def read() -> SeasonProgress | None:
        async with uow() as tx:
            [release] = await tx.wall.releases([show.old_hash])
            return release.progress

    update_url, block = (
        (show.url, "") if what == "посилання оновлюване" else ("", what.split('"')[1])
    )
    assert portal.call(read) == SeasonProgress(
        season=season, have=have, total=total, update_url=update_url, block=block
    )


@when(
    parsers.re(
        r'сезон "(?P<name>[^"]+)" (?P<season>\d+) додано стрімом знову: '
        r"серії 1-(?P<have>\d+) з (?P<total>\d+), "
        r"(?P<kind>посилання оновлюване|magnet)"
    ),
    converters={"season": int, "have": int, "total": int},
)
def streamed_again(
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
    kind: str,
) -> None:
    new = uuid5(NAMESPACE_URL, f"{name}-again").hex.ljust(40, "c")
    url = f"https://prowlarr.test/1/download?link={new}"
    world.again[name] = (new, url)
    _stream(
        portal, uow, clock, streamer, catalog, root,
        name=name, season=season, have=have, total=total, info_hash=new, url=url,
        updatable=kind == "посилання оновлюване",
    )  # fmt: skip


def _season_watches(
    portal: BlockingPortal, uow: UnitOfWorkFactory, hashes: list[str]
) -> list[WallSeries]:
    async def read() -> list[WallSeries]:
        async with uow() as tx:
            return list(await tx.wall.series(hashes))

    return portal.call(read)


@then(
    parsers.re(
        r'за сезоном "(?P<name>[^"]+)" (?P<season>\d+) одне стеження: '
        r'(?P<state>ввімкнене|вимкнене з причиною "(?P<reason>[a-z_]+)"), нова роздача'
    ),
    converters={"season": int},
)
def one_watch_of_season(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    name: str,
    season: int,
    state: str,
    reason: str | None,
) -> None:
    new, url = world.again[name]
    found = _season_watches(portal, uow, [new, world.shows[name].old_hash])
    assert [w.info_hash for w in found] == [new]
    watch = found[0]
    assert (watch.info_hash, watch.season) == (new, season)
    assert watch.enabled is (state == "ввімкнене")
    assert watch.off_reason == (reason or "")
    if watch.enabled:

        async def urls() -> list[str]:
            async with uow() as tx:
                return [
                    w.torrent_url for w in await tx.series.all() if w.info_hash == new
                ]

        assert portal.call(urls) == [url]


@then(parsers.parse('за сезоном "{name}" {season:d} стеження нема'))
def no_watch_of_season(
    portal: BlockingPortal, uow: UnitOfWorkFactory, world: World, name: str, season: int
) -> None:
    assert _season_watches(portal, uow, [world.shows[name].current_hash]) == []


@given(
    parsers.parse(
        'скачано "{name}" сезон {season:d}: серії 1-{have:d} з {total:d}, стеження ввімкнено'
    )
)
def downloaded_show(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    clock: FakeClock,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    catalog: FakeCatalog,
    tmp_path: Path,
    world: World,
    name: str,
    season: int,
    have: int,
    total: int,
) -> None:
    old = uuid5(NAMESPACE_URL, name).hex.ljust(40, "a")
    url = f"https://prowlarr.test/1/download?link={old}"
    world.shows[name] = Show(name, season, url, old, old)
    world.watched = world.watched or name
    streamer.topics[url] = old
    folder = tmp_path / "downloads" / "shows" / f"{name}.S{season:02d}"
    folder.mkdir(parents=True)
    paths = []
    for n in range(1, have + 1):
        path = folder / f"{name}.S{season:02d}E{n:02d}.mkv"
        path.write_bytes(b"x")
        paths.append(path)
    downloads.files[old] = paths
    downloads.put(
        old,
        name=f"{name} · S{season:02d} · {YEAR}",
        progress=1.0,
        content_path=str(folder),
    )
    streamer.files_by_hash[old] = _files(season, range(1, have + 1), name)
    _add_journal(
        portal, uow, world, name,
        downloaded=True,
        progress=SeasonProgress(
            season=season, have=have, total=total, update_url=url
        ),
    )  # fmt: skip
    portal.call(FollowSeries(uow=uow, clock=clock).enable, old)


@given(parsers.parse('торент "{name}" прибрали з qBittorrent'))
def download_removed(downloads: FakeDownloads, world: World, name: str) -> None:
    downloads.items.pop(world.shows[name].current_hash)


@then(
    parsers.parse(
        'нова роздача "{name}" додана в qBittorrent у ту саму теку "{folder}"'
    )
)
def download_added(
    downloads: FakeDownloads, world: World, name: str, folder: str
) -> None:
    new = world.shows[name].current_hash
    assert [h for h, _, _ in downloads.added] == [new]
    assert downloads.folders[new] == folder
    assert downloads.added[0][2] == "slate"


@then(parsers.parse('стару роздачу "{name}" прибрано з qBittorrent без файлів'))
def download_old_removed(downloads: FakeDownloads, world: World, name: str) -> None:
    assert downloads.removed == [(world.shows[name].old_hash, False)]


@then(parsers.parse('файли серій 1-{last:d} "{name}" лишились на диску'))
def download_files_stay(
    downloads: FakeDownloads, world: World, last: int, name: str
) -> None:
    paths = downloads.files[world.shows[name].old_hash]
    assert len(paths) == last
    assert all(p.exists() for p in paths)


@then(parsers.parse('журнал скачування "{name}" веде на нову роздачу'))
def download_journal_moved(
    portal: BlockingPortal, engine: AsyncEngine, world: World, name: str
) -> None:
    async def read() -> list[tuple[str, bool]]:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT info_hash, downloaded FROM views"))
            return [(r[0], r[1]) for r in rows]

    assert portal.call(read) == [(world.shows[name].current_hash, True)]


@then("в qBittorrent нічого не додавали й не прибирали")
def downloads_untouched(downloads: FakeDownloads) -> None:
    assert downloads.added == []
    assert downloads.removed == []
