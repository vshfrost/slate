"""Кроки для features/torrent_file_*.feature."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Literal, cast
from uuid import UUID

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.wall import BuildWall
from application.download.add import DOWNLOAD_JOB, DownloadRelease
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.ports.media import TitleMatch, WorkDetails
from application.ports.messenger import NoticeKind
from application.ports.torrents import TorrentsUnavailable
from application.ports.viewing import View
from application.search.owned import OwnedLookup
from application.series.register import RegisterSeries
from application.settings.desk import FixedSettings
from application.stream.run import STREAM_JOB, StreamRelease
from application.temporary_torrents import TemporaryTorrents
from application.torrent_file.desk import TorrentFileDesk, TorrentFileView
from application.torrent_file.jobs import (
    TORRENT_FILE_CLEAN_JOB,
    TORRENT_FILE_MEASURE_JOB,
)
from application.torrent_file.measure import CleanTorrentFile, MeasureTorrentFile
from application.torrent_file.start import StartTorrentFile
from application.torrent_file.stored import StoredTorrentFiles
from application.works.link import LinkWork
from application.works.poster import POSTER_JOB, FetchPoster
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.library import TorrentFile
from domain.releases.ownership import CHECK_TITLE
from domain.shared.errors import DomainError
from domain.torrent_file.metainfo import RefusedTorrent
from domain.works.work import Work
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.strm import FilesystemStrmLibrary
from infrastructure.torrents.torrserver import TorrServer
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.posters import FakePosters
from tests.support.profile import chain_profile, limit_profile, measure_profile
from tests.support.search import FakeCatalog
from tests.support.torrent_file import hash_of, torrent_file
from tests.support.torrents import FakeDownloads, FakeProbe, FakeStreamer

scenarios(
    "features/torrent_file_parse.feature",
    "features/torrent_file_measure.feature",
    "features/torrent_file_choice.feature",
)

MB = 1024**2
GB = 1024**3


@dataclass
class World:
    content: bytes = b""
    info_hash: str = ""
    record_id: UUID | None = None
    view: TorrentFileView | None = None
    error: str = ""
    options: tuple[TitleMatch, ...] = ()
    stages: list[str] = field(default_factory=list)
    limit_gb: int = 200
    stopped_speed_calls: int = 0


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
def downloads() -> FakeDownloads:
    return FakeDownloads()


@pytest.fixture
def probe() -> FakeProbe:
    return FakeProbe()


@pytest.fixture
def posters() -> FakePosters:
    return FakePosters()


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest.fixture
def desk(
    world: World,
    uow: UnitOfWorkFactory,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    queue: PostgresJobQueue,
    clock: FakeClock,
    ids: SequentialIds,
    starter: StartTorrentFile,
) -> TorrentFileDesk:
    return TorrentFileDesk(
        uow=uow,
        catalog=catalog,
        owned=OwnedLookup(streamer=streamer, downloads=downloads),
        downloads=downloads,
        queue=queue,
        clock=clock,
        ids=ids,
        starter=starter,
        **limit_profile(download_limit_gb=world.limit_gb),
    )


@pytest.fixture
def starter(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    ids: SequentialIds,
) -> StartTorrentFile:
    return StartTorrentFile(
        uow=uow,
        messenger=messenger,
        queue=queue,
        clock=clock,
        ids=ids,
        **chain_profile(),
    )


@pytest.fixture
def measure(
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    probe: FakeProbe,
    clock: FakeClock,
    starter: StartTorrentFile,
    world: World,
) -> MeasureTorrentFile:
    return MeasureTorrentFile(
        uow=uow,
        streamer=streamer,
        probe=probe,
        clock=clock,
        **measure_profile(download_limit_gb=world.limit_gb),
        starter=starter,
        temporary=TemporaryTorrents(),
    )


@pytest.fixture
def clean(uow: UnitOfWorkFactory, streamer: FakeStreamer) -> CleanTorrentFile:
    return CleanTorrentFile(uow=uow, streamer=streamer, temporary=TemporaryTorrents())


@pytest.fixture
def stored(uow: UnitOfWorkFactory) -> StoredTorrentFiles:
    return StoredTorrentFiles(uow=uow)


@dataclass
class Jobs:
    """Виконує задачі виду, як воркер."""

    run: Callable[[str, Callable[[Any], Any]], None]
    stream: Callable[[Any], Any]
    download: Callable[[Any], Any]

    def __call__(self, kind: str, handler: Callable[[Any], Any]) -> None:
        self.run(kind, handler)


@pytest.fixture
def run_jobs(
    portal: BlockingPortal,
    engine: AsyncEngine,
    clock: FakeClock,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    catalog: FakeCatalog,
    ids: SequentialIds,
    stored: StoredTorrentFiles,
    tmp_path: Path,
) -> Jobs:
    (tmp_path / "strm").mkdir()
    works = LinkWork(uow=uow, ids=ids, queue=queue)
    stream = StreamRelease(
        searches=uow,
        viewing=uow,
        messenger=messenger,
        queue=queue,
        clock=clock,
        catalog=catalog,
        streamer=streamer,
        library=FilesystemStrmLibrary(str(tmp_path / "strm")),
        stream_base="http://slate.test",
        media_server=FakeMediaServer(),
        series=RegisterSeries(
            uow=uow, catalog=catalog, clock=clock, settings=FixedSettings()
        ),
        fulfilled=stored.forget,
        works=works,
    )
    download = DownloadRelease(
        searches=uow,
        viewing=uow,
        messenger=messenger,
        queue=queue,
        clock=clock,
        catalog=catalog,
        streamer=streamer,
        downloads=downloads,
        **limit_profile(download_limit_gb=200),
        fulfilled=stored.forget,
        works=works,
    )

    def run(kind: str, handler: Callable[[Any], Any]) -> None:
        only = PostgresJobQueue(engine, clock, only=(kind,))

        async def go() -> None:
            while (job := await only.claim("test")) is not None:
                await handler(job.payload)
                await only.complete(job.id, attempt=job.attempts)

        portal.call(go)

    return Jobs(run=run, stream=stream.execute, download=download.execute)


@pytest.fixture(autouse=True)
def _logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)


# --- дано -------------------------------------------------------------------


@given(parsers.parse('в базі є людина чату "{chat_user_id}"'))
def person(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    ids: SequentialIds,
    chat_user_id: str,
) -> None:
    entry = ProvisionEntry(ChatUserId(chat_user_id), Role.USER)
    portal.call(ProvisionUsers(uow=uow, ids=ids).execute, [entry])


@given(parsers.parse("ліміт скачувань {gb:d} ГБ"))
def limit(world: World, gb: int) -> None:
    world.limit_gb = gb


@given(parsers.parse("відео у файлі триває {minutes:d} хвилин"))
def duration(probe: FakeProbe, minutes: int) -> None:
    probe.duration = minutes * 60.0


@given(parsers.parse('торент "{name}" уже є в TorrServer'))
def already_in_torrserver(streamer: FakeStreamer, world: World, name: str) -> None:
    world.content = _make(name, [(f"{name}/film.mkv", 30720)])
    streamer.torrents[hash_of(world.content)] = name


@given(parsers.parse("на диску вільно {gb:d} ГБ"))
def free_space(downloads: FakeDownloads, gb: int) -> None:
    downloads.free = gb * GB


def _in_collection(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    title: str,
    tmdb_id: int,
    info_hash: str,
) -> None:
    async def add() -> None:
        user = await _user(uow)
        work = Work(id=UUID(int=7), kind="movie", title=title, tmdb_id=tmdb_id)
        async with uow() as tx:
            await tx.works.add(work)
            await tx.viewing.add_view(
                View(
                    id=UUID(int=8),
                    user_id=user,
                    title=title,
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash,
                    watched_at=FakeClock().now(),
                    work_id=work.id,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('твір "{title}" з id {tmdb_id:d} є в колекції з цим торентом'))
def in_collection(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    world: World,
    title: str,
    tmdb_id: int,
) -> None:
    _in_collection(portal, uow, title, tmdb_id, hash_of(world.content))


@given(
    parsers.parse(
        'твір "{title}" з id {tmdb_id:d} є в колекції з торентом, якого вже нема'
    )
)
def in_collection_gone(
    portal: BlockingPortal, uow: UnitOfWorkFactory, title: str, tmdb_id: int
) -> None:
    _in_collection(portal, uow, title, tmdb_id, "f" * 40)


@given(parsers.parse("TorrServer заміряє {mbps:d} Мбіт/с"))
def measures(streamer: FakeStreamer, mbps: int) -> None:
    streamer.speeds = [float(mbps)]


@given("TorrServer нічого не качає")
def measures_nothing(streamer: FakeStreamer) -> None:
    streamer.speeds = []


@given("ffprobe не читає файл")
def probe_fails(probe: FakeProbe) -> None:
    probe.failing = True


@given(parsers.parse('TMDB дає назви "{ua}" і "{en}", рік {year:d}'))
def work_names(catalog: FakeCatalog, ua: str, en: str, year: int) -> None:
    catalog.work = WorkDetails(ua=ua, en=en, year=year)


@given("каталог назв не відповідає")
def catalog_down(catalog: FakeCatalog) -> None:
    catalog.down = True


@given(parsers.parse('каталог за назвою "{title}" мовою "{language}" знає твори:'))
def catalog_knows(
    catalog: FakeCatalog, title: str, language: str, datatable: list[list[str]]
) -> None:
    catalog.options[title, language] = [
        TitleMatch(
            tmdb_id=int(tmdb),
            kind=cast(Literal["movie", "tv"], kind),
            title=name,
            year=int(year),
        )
        for tmdb, kind, name, year in datatable[1:]
    ]


@given(parsers.parse('в каталозі твір "{title}" має постер "{url}"'))
def catalog_poster(catalog: FakeCatalog, title: str, url: str) -> None:
    for key, found in catalog.options.items():
        catalog.options[key] = [
            replace(match, poster=url) if match.title == title else match
            for match in found
        ]


def _make(name: str, files: list[tuple[str, int]]) -> bytes:
    return torrent_file(
        name, [(path.removeprefix(f"{name}/"), size * MB) for path, size in files]
    )


async def _user(uow: UnitOfWorkFactory) -> Any:
    async with uow() as tx:
        user = await tx.users.find_by_chat_user_id(ChatUserId("1002"))
    assert user is not None
    return user.id


def _upload(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    desk: TorrentFileDesk,
    streamer: FakeStreamer,
    world: World,
    name: str,
    datatable: list[list[str]],
) -> None:
    files = [(path, int(size)) for path, size in datatable[1:]]
    world.content = _make(name, files)
    world.info_hash = hash_of(world.content)
    streamer.files_by_hash[world.info_hash] = [
        TorrentFile(number, size * MB, path)
        for number, (path, size) in enumerate(files, start=1)
    ]
    _receive(portal, uow, desk, streamer, world)


def _receive(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    desk: TorrentFileDesk,
    streamer: FakeStreamer,
    world: World,
) -> None:
    user = portal.call(_user, uow)
    try:
        world.view = portal.call(desk.receive, world.content, user)
    except RefusedTorrent as error:
        world.error = str(error)
        return
    world.record_id = world.view.id
    streamer.topics[f"slate-file:{world.record_id.hex}"] = world.info_hash


@given(
    parsers.parse('людина дала файл .torrent "{name}" з файлами:'),
    target_fixture="uploaded",
)
@when(
    parsers.parse('людина дає файл .torrent "{name}" з файлами:'),
    target_fixture="uploaded",
)
def upload(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    desk: TorrentFileDesk,
    streamer: FakeStreamer,
    world: World,
    name: str,
    datatable: list[list[str]],
) -> None:
    _upload(portal, uow, desk, streamer, world, name, datatable)


@when(parsers.parse("людина дає {what}"))
def upload_bad(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    desk: TorrentFileDesk,
    streamer: FakeStreamer,
    world: World,
    what: str,
) -> None:
    good = torrent_file("Film.2020", [("Film.2020/f.mkv", 10 * MB)])
    world.content = {
        "текстовий файл": b"hello, not a torrent",
        "обірваний файл .torrent": good[: len(good) // 2],
        "файл .torrent на 11 МБ": b"d" + b"x" * (11 * MB),
        "файл .torrent без відео": torrent_file(
            "Film.2020", [("Film.2020/info.nfo", MB)]
        ),
    }[what]
    world.info_hash = ""
    _receive(portal, uow, desk, streamer, world)


# --- коли -------------------------------------------------------------------


def _id(world: World) -> UUID:
    assert world.record_id is not None, "файл ще не дано"
    return world.record_id


def _state(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World
) -> TorrentFileView:
    return portal.call(desk.get, _id(world))


@when("виконується замір")
@given("виконується замір")
def run_measure(
    run_jobs: Jobs,
    measure: MeasureTorrentFile,
    streamer: FakeStreamer,
    probe: FakeProbe,
    portal: BlockingPortal,
    desk: TorrentFileDesk,
    world: World,
) -> None:
    async def watch_speed() -> None:
        world.stages.append((await desk.get(_id(world))).stage.value)

    async def watch_probe() -> None:
        world.stages.append((await desk.get(_id(world))).stage.value)

    if streamer.on_speed is None:
        streamer.on_speed = watch_speed
    probe.on_probe = watch_probe
    run_jobs(TORRENT_FILE_MEASURE_JOB, measure.execute)


@when("slate перезапущено")
def restarted(world: World) -> None:
    """Усе, що slate знає про вибір, лежить у базі: нові об'єкти беруть його звідти."""


@when("виконується додавання на стрім")
@given("виконується додавання на стрім")
def run_stream(run_jobs: Jobs) -> None:
    run_jobs(STREAM_JOB, run_jobs.stream)


@when("виконується додавання на скачування")
def run_download(run_jobs: Jobs) -> None:
    run_jobs(DOWNLOAD_JOB, run_jobs.download)


@when("виконується завантаження постера")
def run_poster(run_jobs: Jobs, uow: UnitOfWorkFactory, posters: FakePosters) -> None:
    run_jobs(POSTER_JOB, FetchPoster(uow=uow, posters=posters).execute)


@when("виконується прибирання")
@given("виконується прибирання")
def run_clean(run_jobs: Jobs, clean: CleanTorrentFile) -> None:
    run_jobs(TORRENT_FILE_CLEAN_JOB, clean.execute)


@when(parsers.parse('людина вибирає "{action}"'))
def choose(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, action: str
) -> None:
    try:
        world.view = portal.call(desk.choose, _id(world), action)
    except DomainError as error:
        world.error = error.message


@given("людина натиснула «Виріши за мене»")
@when("людина натискає «Виріши за мене»")
def auto(portal: BlockingPortal, desk: TorrentFileDesk, world: World) -> None:
    world.view = portal.call(desk.choose, _id(world), "auto")


@given(parsers.parse('під час заміру людина вибирає "{action}"'))
def choose_while_measuring(
    streamer: FakeStreamer, desk: TorrentFileDesk, world: World, action: str
) -> None:
    async def pick() -> None:
        if world.stopped_speed_calls == 0:
            await desk.choose(_id(world), action)
        world.stopped_speed_calls += 1

    streamer.on_speed = pick


@when(parsers.parse('людина шукає твір за назвою "{query}"'))
def search_work(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, query: str
) -> None:
    world.options = portal.call(desk.works, _id(world), query)


@when(parsers.parse("людина вибирає твір {tmdb_id:d}"))
def pick_work(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, tmdb_id: int
) -> None:
    try:
        world.view = portal.call(desk.pick, _id(world), tmdb_id, "movie")
    except DomainError as error:
        world.error = error.message


@given("збій лишив тимчасовий торент у TorrServer")
def leftover(streamer: FakeStreamer, world: World) -> None:
    streamer.torrents[world.info_hash] = CHECK_TITLE


# --- тоді -------------------------------------------------------------------


def _view(world: World) -> TorrentFileView:
    assert world.view is not None, f"відповіді нема, відмова: {world.error!r}"
    return world.view


@then(parsers.parse('slate називає файл "{name}"'))
def named(world: World, name: str) -> None:
    assert _view(world).name == name


@then(parsers.parse("розмір файлу {mb:d} МБ"))
def size(world: World, mb: int) -> None:
    assert _view(world).size == mb * MB


@then(parsers.parse('у списку файлів "{path}" на {mb:d} МБ'))
def listed(world: World, path: str, mb: int) -> None:
    assert (path, mb * MB) in [(f.path, f.length) for f in _view(world).files]


@then("файл влізе на диск")
def fits(world: World) -> None:
    assert _view(world).fits is True


@then("файл не влізе на диск")
def no_fit(world: World) -> None:
    assert _view(world).fits is False


@then(parsers.parse("бракує {mb:d} МБ"))
def short_of(world: World, mb: int) -> None:
    assert _view(world).short == mb * MB


@then("нічого не бракує")
def nothing_short(world: World) -> None:
    assert _view(world).short is None


@then(parsers.parse('можна відкрити картку тайтла "{title}"'))
def card_of(world: World, title: str) -> None:
    assert _view(world).card == str(UUID(int=7))
    assert (_view(world).work or pytest.fail("твору нема")).title == title


@then("картки тайтла нема")
def no_card(world: World) -> None:
    assert _view(world).card is None


@then("нова роздача замінить активну версію")
def replaces(world: World) -> None:
    assert _view(world).replaces is True


@then("активної версії нема")
def no_replace(world: World) -> None:
    assert _view(world).replaces is False


@then("файл ще не додано")
def not_added(world: World) -> None:
    assert _view(world).owned == ""


@then(parsers.parse('файл уже додано: "{label}"'))
def added(world: World, label: str) -> None:
    assert _view(world).owned == label


@then(parsers.parse('пропонується твір "{title}" {year:d}'))
def proposed(world: World, title: str, year: int) -> None:
    work = _view(world).work
    assert work is not None
    assert (work.title, work.year) == (title, year)


@then("сумніву нема")
def no_doubt(world: World) -> None:
    assert _view(world).doubt is False


@then("твір не запропоновано, є сумнів")
def doubt(world: World) -> None:
    assert (_view(world).work, _view(world).doubt) == (None, True)


@then("твір не запропоновано, нема сумніву")
def no_work(world: World) -> None:
    assert (_view(world).work, _view(world).doubt) == (None, False)


@then(parsers.parse("на вибір {count:d} твори"))
def options_count(world: World, count: int) -> None:
    assert len(_view(world).options) == count


@then(parsers.parse('у списку творів {count:d} назви, першою "{first}"'))
def works_listed(world: World, count: int, first: str) -> None:
    assert len(world.options) == count
    assert world.options[0].title == first


@then(parsers.parse('slate відмовляє: "{message}"'))
def refused(world: World, message: str) -> None:
    assert world.error == message


@then("у відповіді й логах нема адрес трекерів і вмісту файлу")
def nothing_leaks(world: World, caplog: pytest.LogCaptureFixture) -> None:
    shown = repr(_view(world))
    for secret in (
        "tracker.example",
        "sekret0123456789",
        world.content[:40].decode(errors="replace"),
    ):
        assert secret not in shown
        assert secret not in caplog.text


@then(parsers.parse('етап "{stage}"'))
def stage_is(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, stage: str
) -> None:
    assert _state(portal, desk, world).stage.value == stage


@then(parsers.parse('етапи під час заміру: "{first}", "{second}"'))
def stages_seen(world: World, first: str, second: str) -> None:
    assert world.stages[0] == first
    assert world.stages[-1] == second


@then(parsers.parse('порада "{advice}"'))
def advice_is(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, advice: str
) -> None:
    assert _state(portal, desk, world).advice == advice


@then(
    parsers.parse(
        "виміряна швидкість {mbps:d} Мбіт/с, потрібний бітрейт {bitrate:g} Мбіт/с"
    )
)
def numbers(
    portal: BlockingPortal,
    desk: TorrentFileDesk,
    world: World,
    mbps: int,
    bitrate: float,
) -> None:
    state = _state(portal, desk, world)
    assert (state.measured_mbps, state.bitrate_mbps) == (float(mbps), bitrate)


@then(parsers.parse('причина "{why}"'))
def why_is(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, why: str
) -> None:
    state = _state(portal, desk, world)
    assert why in (state.why, state.reason)


@then("поради нема")
def no_advice(portal: BlockingPortal, desk: TorrentFileDesk, world: World) -> None:
    assert _state(portal, desk, world).advice == ""


@then("торента в TorrServer нема")
def torrent_gone(streamer: FakeStreamer) -> None:
    assert streamer.torrents == {}


@then("торент в TorrServer лишився")
def torrent_kept(streamer: FakeStreamer, world: World) -> None:
    assert world.info_hash in streamer.torrents
    assert streamer.removed == []


@then("замір зупинено до кінця, ffprobe не питали")
def stopped(streamer: FakeStreamer, probe: FakeProbe) -> None:
    assert len(streamer.speed_waits) == 1
    assert probe.calls == []


def _queued(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock, kind: str
) -> int:
    only = PostgresJobQueue(engine, clock, only=(kind,))

    async def count() -> int:
        found = 0
        while (job := await only.claim("test")) is not None:
            found += 1
            await only.complete(job.id, attempt=job.attempts)
        return found

    return portal.call(count)


@then("додавання на стрім стоїть у черзі")
def stream_queued(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock
) -> None:
    assert _queued(portal, engine, clock, STREAM_JOB) == 1


@then("додавання на скачування стоїть у черзі")
def download_queued(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock
) -> None:
    assert _queued(portal, engine, clock, DOWNLOAD_JOB) == 1


@then("жодного додавання в черзі нема")
def nothing_queued(
    portal: BlockingPortal, engine: AsyncEngine, clock: FakeClock
) -> None:
    assert _queued(portal, engine, clock, STREAM_JOB) == 0
    assert _queued(portal, engine, clock, DOWNLOAD_JOB) == 0


@then(parsers.parse('людині сказано "{text}"'))
def told(messenger: FakeMessenger, text: str) -> None:
    assert any(text in m.text for m in messenger.sent)


@then("додавання показано в дзвіночку як «Виріши за мене»")
def decided_adding(messenger: FakeMessenger) -> None:
    assert [m.notice for m in messenger.sent] == [NoticeKind.DECIDED]


@then("це повідомлення показано в дзвіночку як «Виріши за мене»")
def decided_nothing(messenger: FakeMessenger) -> None:
    assert [m.notice for m in messenger.sent if "нічого не додано" in m.text] == [
        NoticeKind.DECIDED
    ]


@then(parsers.parse('стан файлу каже "{note}"'))
def note_is(
    portal: BlockingPortal, desk: TorrentFileDesk, world: World, note: str
) -> None:
    assert _state(portal, desk, world).note == note


async def _card(uow: UnitOfWorkFactory) -> Any:
    async with uow() as tx:
        entries = await tx.viewing.journal(limit=10, offset=0)
        assert len(entries) == 1, "у журналі має бути один запис"
        card = await tx.viewing.journal_card(entries[0].id)
        work = await tx.works.of_view(entries[0].id)
    return card, work


@then(parsers.parse('в журналі трекер "{tracker}", назва роздачі "{name}"'))
def journal_tracker(
    portal: BlockingPortal, uow: UnitOfWorkFactory, tracker: str, name: str
) -> None:
    card, _ = portal.call(_card, uow)
    assert (card.tracker, card.original_title) == (tracker, name)


@then(parsers.parse('в журналі є дані файлу й порада "{advice}"'))
def journal_file(portal: BlockingPortal, uow: UnitOfWorkFactory, advice: str) -> None:
    card, _ = portal.call(_card, uow)
    assert card.file is not None
    assert card.advice == advice
    assert card.seeders is None
    assert card.release_size == 30720 * MB


@then(parsers.parse('в журналі твір "{title}"'))
def journal_work(portal: BlockingPortal, uow: UnitOfWorkFactory, title: str) -> None:
    _, work = portal.call(_card, uow)
    assert work is not None
    assert title in (work.title, work.other_title)


@then(parsers.parse('у вікні постер "{url}"'))
def window_poster(world: World, url: str) -> None:
    work = _view(world).work
    assert work is not None
    assert work.poster == url


@then(parsers.parse('на стіні у "{title}" постер — мала копія slate'))
def wall_poster(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    title: str,
) -> None:
    _, work = portal.call(_card, uow)
    assert work is not None
    wall = BuildWall(uow=uow, streamer=streamer, downloads=downloads)
    page = portal.call(lambda: wall.execute(offset=0, limit=50))
    shown = [item for item in page.items if item.title == title]
    assert [item.poster for item in shown] == [f"/works/{work.id}/poster?size=small"]


@then(parsers.parse('копію постера взято з "{url}"'))
def poster_source(
    portal: BlockingPortal, uow: UnitOfWorkFactory, posters: FakePosters, url: str
) -> None:
    _, work = portal.call(_card, uow)
    assert work is not None
    assert posters.calls[0] == url

    async def stored() -> bytes | None:
        async with uow() as tx:
            return await tx.works.poster(work.id, small=False)

    assert portal.call(stored) == f"image:{url}".encode()


@then("qBittorrent отримав роздачу")
def qbit_got(downloads: FakeDownloads, world: World) -> None:
    assert [h for h, _, _ in downloads.added] == [world.info_hash]


async def _content(uow: UnitOfWorkFactory, record_id: UUID) -> bytes | None:
    async with uow() as tx:
        record = await tx.torrent_files.get(record_id)
    assert record is not None
    return record.content


@then("вміст файлу .torrent прибрано")
def content_gone(portal: BlockingPortal, uow: UnitOfWorkFactory, world: World) -> None:
    assert portal.call(_content, uow, _id(world)) is None


def _adapter(stored: StoredTorrentFiles) -> TorrServer:
    return TorrServer(
        base_url="http://torrserver.test",
        prowlarr_url="http://prowlarr.test",
        api_key="k",
        stored=stored.content,
    )


@then("TorrServer читає збережений файл за лінком")
def adapter_reads(
    portal: BlockingPortal, stored: StoredTorrentFiles, world: World
) -> None:
    source = portal.call(_adapter(stored).load, f"slate-file:{_id(world).hex}", 5.0)
    assert source.info_hash == world.info_hash
    assert source.content == world.content


@then("збережений файл за лінком прочитати не можна")
def adapter_refuses(
    portal: BlockingPortal, stored: StoredTorrentFiles, world: World
) -> None:
    with pytest.raises(TorrentsUnavailable):
        portal.call(_adapter(stored).load, f"slate-file:{_id(world).hex}", 5.0)
