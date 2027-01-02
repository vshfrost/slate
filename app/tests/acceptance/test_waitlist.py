"""Кроки для features/wait_*.feature: лист очікування на справжньому Postgres."""

import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.add import DOWNLOAD_JOB, DownloadRelease
from application.download.remove import DownloadClicks
from application.download.space import SpaceLeft
from application.download.watch import READY_JOB, WatchDownload
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.now.remove import NowClicks
from application.now.show import NowList
from application.one_version import ONE_VERSION_JOB, OneVersion
from application.ports.job_queue import Job
from application.ports.media import TitleMatch, WorkDetails
from application.ports.messenger import Button, NoticeKind, OutgoingMessage
from application.ports.playback import Found
from application.ports.searches import SearchRecord
from application.ports.torrents import TorrentFile
from application.ports.viewing import View
from application.ports.waitlist import WaitEntry
from application.search.check import (
    SEARCH_CHECK_JOB,
    WAIT_DELIVER_JOB,
    CheckFile,
    SearchCheck,
)
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.run import RunSearch
from application.search.start import StartSearch
from application.search.trackers import EnabledTrackers
from application.series.register import RegisterSeries
from application.settings.desk import FixedSettings, SettingsDesk
from application.settings.schedule import ConfiguredScheduler
from application.stream.cleanup import StreamCleanup
from application.stream.jobs import STREAM_CLEANUP_JOB
from application.stream.run import STREAM_JOB, StreamRelease
from application.waitlist.auto import AutoAdd
from application.waitlist.auto_done import WAIT_VERIFY_JOB, AutoDone
from application.waitlist.check import (
    WAIT_CHECK_JOB,
    WAIT_SCAN_JOB,
    DeliverWait,
    ScanWaitlist,
    WaitSearch,
)
from application.waitlist.desk import WaitDesk
from application.waitlist.fulfil import FulfilWait
from application.waitlist.now import CheckWaitNow
from application.waitlist.replaceable import Replaceable
from application.works.link import LinkWork
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.releases.file_facts import AudioFacts, FileFacts
from domain.releases.library import links_to, stream_line
from domain.releases.seasons import season_of
from domain.search.releases import FoundRelease, other_language
from domain.waitlist.conditions import Conditions
from domain.works.work import WorkFacts
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.downloads import FilesystemDownloadsFolder
from infrastructure.library.strm import FilesystemStrmLibrary
from infrastructure.media.jellyfin_catalog import JellyfinCatalog
from infrastructure.media.tvmaze import TvmazeShows
from infrastructure.media.wikidata import WikidataRuntimes
from infrastructure.remux.ffmpeg import FfmpegFiles
from tests.support.clock import FakeClock
from tests.support.concurrency import TaskGroupConcurrently
from tests.support.ids import SequentialIds
from tests.support.jellyfin_catalog import API_KEY, BASE_URL, FakeJellyfinSearch
from tests.support.jellyfin_catalog import Work as JellyfinWork
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.playback import FakePlayback
from tests.support.posters import FakePosters
from tests.support.profile import chain_profile, limit_profile, search_profile
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.series import series_list
from tests.support.torrents import (
    FakeDownloads,
    FakeProbe,
    FakeStreamer,
    info_hash_of,
)
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import Watched
from tests.support.watched import watched as watched_parts
from tests.support.wikidata import BASE_URL as WIKIDATA_URL
from tests.support.wikidata import FakeWikidata

scenarios(
    "features/wait_list.feature",
    "features/wait_check.feature",
    "features/wait_picks.feature",
    "features/wait_notify.feature",
    "features/wait_schedule.feature",
    "features/wait_buttons.feature",
    "features/wait_files.feature",
    "features/wait_read_files.feature",
    "features/wait_confirm.feature",
    "features/wait_choose.feature",
    "features/wait_confirm_limits.feature",
    "features/wait_movie.feature",
    "features/wait_language.feature",
    "features/wait_quality.feature",
    "features/wait_conditions.feature",
    "features/wait_version_order.feature",
    "features/wait_manual.feature",
    "features/wait_changes.feature",
    "features/wait_guards.feature",
    "features/wait_auto_add.feature",
    "features/wait_auto_state.feature",
    "features/wait_auto_failures.feature",
    "features/wait_auto_quality.feature",
    "features/wait_auto_space.feature",
    "features/wait_auto_legacy.feature",
    "features/wait_replace.feature",
    "features/wait_replace_failures.feature",
    "features/wait_replace_restart.feature",
    "features/wait_replace_remove.feature",
)

GB = 1024**3
KYIV = ZoneInfo("Europe/Kyiv")
OFFER_END = ": зʼявилась роздача"
ADDED_END = ": додано"
POSTER = "https://image.tmdb.org/t/p/w500"


@dataclass(frozen=True)
class Work:
    kind: Literal["movie", "tv"]
    details: WorkDetails


@dataclass
class World:
    """Усе, що сценарій задає й перевіряє."""

    uow: UnitOfWorkFactory
    engine: AsyncEngine
    queue: PostgresJobQueue
    clock: FakeClock
    ids: SequentialIds
    root: Path
    messenger: FakeMessenger = field(default_factory=FakeMessenger)
    catalog: FakeCatalog = field(default_factory=FakeCatalog)
    index: FakeIndex = field(default_factory=FakeIndex)
    probe: FakeProbe = field(default_factory=FakeProbe)
    downloads: FakeDownloads = field(default_factory=FakeDownloads)
    works: dict[int, Work] = field(default_factory=dict)
    # Фейки під справжнім каталогом (`catalog.real`).
    jellyfin: FakeJellyfinSearch = field(default_factory=FakeJellyfinSearch)
    wikidata: FakeWikidata = field(default_factory=FakeWikidata)
    check_jobs: list[Job] = field(
        default_factory=list
    )  # останні задачі перевірки тайтлів
    deliveries: list[Job] = field(
        default_factory=list
    )  # виконані задачі надсилання листа
    media: FakeMediaServer = field(default_factory=FakeMediaServer)
    # Збирання автододавання: без нього лист лише пропонує, як до SL-187.
    auto_wired: bool = False
    playback: FakePlayback = field(default_factory=FakePlayback)
    ordered: list[Job] = field(default_factory=list)  # виконані замовлення з листа
    verified: list[Job] = field(default_factory=list)  # виконані перевірки Jellyfin
    watched: list[Job] = field(default_factory=list)  # виконані перевірки скачування

    @property
    def desk(self) -> SettingsDesk:
        return SettingsDesk(uow=self.uow, clock=self.clock)

    def __post_init__(self) -> None:
        self.streamer = FakeStreamer(self.clock)
        self.owned = OwnedLookup(streamer=self.streamer, downloads=self.downloads)

    def chat(self) -> HandleChatMessage:
        return HandleChatMessage(
            start_search=StartSearch(
                messenger=self.messenger,
                queue=self.queue,
                ids=self.ids,
                clock=self.clock,
            ),
            now_list=self._now_list(),
            waitlist=wait_list(self.uow, self.messenger),
            watched_list=self._watched().listing,
            watched_notes=self._watched().notes,
            log_view=self._watched().log,
            find_question=FindQuestion(
                uow=self.uow, questioner=self.messenger, clock=self.clock
            ),
            series_list=series_list(self.uow, self.messenger),
            uow=self.uow,
            messenger=self.messenger,
            access_log=LoggingAccessLog(),
            version="test",
            ids=SequentialIds(start=500),
        )

    def clicks(self) -> HandleChatClick:
        return HandleChatClick(
            search_clicks=SearchClicks(
                uow=self.uow,
                messenger=self.messenger,
                clock=self.clock,
                queue=self.queue,
                owned=self.owned,
                streamer=self.streamer,
                ids=self.ids,
                waiting=add_to_waitlist(
                    self.uow, self.messenger, self.clock, self.ids, self.catalog
                ),
            ),
            download_clicks=DownloadClicks(
                queue=self.queue,
                downloads=self.downloads,
                messenger=self.messenger,
                clock=self.clock,
                viewing=self.uow,
                replaceable=Replaceable(uow=self.uow),
            ),
            now_clicks=NowClicks(
                streamer=self.streamer,
                messenger=self.messenger,
                queue=self.queue,
                clock=self.clock,
                listing=self._now_list(),
            ),
            wait_clicks=wait_clicks(
                self.uow, self.messenger, self.queue, self.clock, self.ids
            ),
            watched_clicks=self._watched().clicks,
            series_list=series_list(self.uow, self.messenger),
            uow=self.uow,
            messenger=self.messenger,
            access_log=LoggingAccessLog(),
            version="test",
            ids=SequentialIds(start=600),
        )

    def run_search(self) -> RunSearch:
        return RunSearch(
            uow=self.uow,
            index=EnabledTrackers(
                index=self.index,
                settings=SettingsDesk(uow=self.uow, clock=self.clock),
            ),
            catalog=self.catalog,
            messenger=self.messenger,
            clock=self.clock,
            **search_profile(self.desk),
            queue=self.queue,
            owned=self.owned,
            concurrently=TaskGroupConcurrently(),
        )

    def check_waiting(self) -> WaitSearch:
        return WaitSearch(
            uow=self.uow,
            searches=self.uow,
            search=self.run_search(),
            clock=self.clock,
            ids=self.ids,
        )

    def search_check(self) -> SearchCheck:
        """Перевірка роздачі, як її виконує воркер; лист чекає на ті самі задачі, що й пошук."""
        return SearchCheck(
            uow=self.uow,
            messenger=self.messenger,
            check_file=CheckFile(
                streamer=self.streamer,
                probe=self.probe,
                owned=self.owned,
                clock=self.clock,
                read_files=self.uow,
                **search_profile(self.desk),
            ),
            clock=self.clock,
            queue=self.queue,
        )

    def deliver_wait(self) -> DeliverWait:
        return DeliverWait(
            uow=self.uow,
            searches=self.uow,
            messenger=self.messenger,
            ids=self.ids,
            **chain_profile(self.desk),
            space=self.space() if self.auto_wired else None,
            auto=self.auto_add() if self.auto_wired else None,
        )

    @property
    def downloads_dir(self) -> Path:
        path = self.root / "downloads"
        (path / "movies").mkdir(parents=True, exist_ok=True)
        (path / "shows").mkdir(exist_ok=True)
        return path

    def space(self) -> SpaceLeft:
        return SpaceLeft(
            viewing=self.uow, downloads=self.downloads, **chain_profile(self.desk)
        )

    @property
    def strm_root(self) -> Path:
        path = self.root / "strm"
        path.mkdir(exist_ok=True)
        return path

    def one_version(self) -> OneVersion:
        root = str(self.downloads_dir)
        return OneVersion(
            viewing=self.uow,
            catalog=self.catalog,
            downloads=self.downloads,
            media_server=self.media,
            queue=self.queue,
            clock=self.clock,
            library=FilesystemStrmLibrary(str(self.strm_root)),
            files=FfmpegFiles(downloads_dir=root, save_path=root),
            folder=FilesystemDownloadsFolder(root, root),
        )

    def auto_add(self) -> AutoAdd:
        return AutoAdd(
            viewing=self.uow,
            downloads=self.downloads,
            clicks=wait_clicks(
                self.uow, self.messenger, self.queue, self.clock, self.ids
            ),
            one_version=self.one_version(),
            library=FilesystemStrmLibrary(str(self.strm_root)),
        )

    def auto_done(self) -> AutoDone:
        root = str(self.downloads_dir)
        return AutoDone(
            uow=self.uow,
            viewing=self.uow,
            messenger=self.messenger,
            clock=self.clock,
            downloads=self.downloads,
            media_server=self.media,
            files=FfmpegFiles(downloads_dir=root, save_path=root),
            playback=self.playback,
            queue=self.queue,
            library=FilesystemStrmLibrary(str(self.strm_root)),
            one_version=self.one_version(),
            streamer=self.streamer,
        )

    def wait_desk(self) -> WaitDesk:
        return WaitDesk(
            uow=self.uow,
            waiting=add_to_waitlist(
                self.uow, self.messenger, self.clock, self.ids, self.catalog
            ),
            clicks=wait_clicks(
                self.uow, self.messenger, self.queue, self.clock, self.ids
            ),
            listing=wait_list(self.uow, self.messenger),
            posters=FakePosters(),
            settings=self.desk,
            searches=self.uow,
            queue=self.queue,
            clock=self.clock,
        )

    def check_now(self) -> CheckWaitNow:
        return CheckWaitNow(uow=self.uow, queue=self.queue, clock=self.clock)

    def scan(self) -> ScanWaitlist:
        return ScanWaitlist(
            uow=self.uow, queue=self.queue, clock=self.clock, settings=FixedSettings()
        )

    def _watched(self) -> Watched:
        return watched_parts(
            self.uow, self.messenger, self.clock, SequentialIds(start=700)
        )

    def _now_list(self) -> NowList:
        return NowList(
            streamer=self.streamer,
            downloads=self.downloads,
            messenger=self.messenger,
            queue=self.queue,
            clock=self.clock,
        )


@pytest.fixture
def world(
    engine: AsyncEngine,
    queue: PostgresJobQueue,
    clock: FakeClock,
    ids: SequentialIds,
    tmp_path: Path,
) -> World:
    return World(
        uow=unit_of_work_factory(engine),
        engine=engine,
        queue=queue,
        clock=clock,
        ids=ids,
        root=tmp_path,
    )


def _entries(portal: BlockingPortal, world: World) -> list[WaitEntry]:
    async def read() -> list[WaitEntry]:
        async with world.uow() as tx:
            return await tx.waitlist.all()

    return portal.call(read)


def _jobs(portal: BlockingPortal, world: World, *kinds: str) -> list[Job]:
    """Забирає з черги готові задачі цих видів."""
    found: list[Job] = []
    only = PostgresJobQueue(world.engine, world.clock, only=kinds)

    async def drain() -> None:
        while (job := await only.claim("test")) is not None:
            await only.complete(job.id, attempt=job.attempts)
            found.append(job)

    portal.call(drain)
    return found


def _finish_checks(
    portal: BlockingPortal, world: World, limit: int | None = None
) -> None:
    """Перевірки роздач і надсилання листа: бере з черги й виконує, як воркер; `limit` — скільки задач узяти."""
    only = PostgresJobQueue(
        world.engine, world.clock, only=(SEARCH_CHECK_JOB, WAIT_DELIVER_JOB)
    )

    async def run() -> None:
        done = 0
        while limit is None or done < limit:
            job = await only.claim("test")
            if job is None:
                return
            if job.kind == WAIT_DELIVER_JOB:
                world.deliveries.append(job)
                await world.deliver_wait().execute(job.payload)
            else:
                await world.search_check().execute(job.payload)
            await only.complete(job.id, attempt=job.attempts)
            done += 1

    portal.call(run)


def _offers(world: World) -> list[OutgoingMessage]:
    return [m for m in world.messenger.sent if m.title.endswith(OFFER_END)]


def _buttons(message: OutgoingMessage) -> list[Button]:
    """Кнопки під повідомленням і кнопки rich-картки: клітинки таблиць теж."""
    rows = [button for row in message.buttons for button in row]
    return rows + [b for block in message.card or () for b in block.buttons]


def _labels(message: OutgoingMessage) -> list[str]:
    return [button.text for button in _buttons(message)]


def _quoted(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split(",")]


def _press(
    portal: BlockingPortal,
    world: World,
    person: str,
    message: OutgoingMessage,
    label: str,
) -> None:
    button = next(b for b in _buttons(message) if b.text == label)
    data = {"action": button.action.value, **button.args}
    portal.call(world.clicks().execute, ChatPerson(person), data)


@given(parsers.parse('в базі є admin "{admin}" і user "{user}"'))
def people(portal: BlockingPortal, world: World, admin: str, user: str) -> None:
    entries = [
        ProvisionEntry(ChatUserId(admin), Role.ADMIN),
        ProvisionEntry(ChatUserId(user), Role.USER),
    ]
    portal.call(ProvisionUsers(uow=world.uow, ids=world.ids).execute, entries)


@given(parsers.parse('TMDB: фільм {number:d} "{ua}" / "{en}" року {year:d}'))
def movie(world: World, number: int, ua: str, en: str, year: int) -> None:
    world.works[number] = Work("movie", WorkDetails(ua=ua, en=en, year=year))
    _known(world, number)


@given(
    parsers.parse(
        'TMDB: серіал {number:d} "{ua}" / "{en}" року {year:d}, найновіший сезон {season:d}'
    )
)
def series(world: World, number: int, ua: str, en: str, year: int, season: int) -> None:
    world.works[number] = Work("tv", WorkDetails(ua=ua, en=en, year=year))
    _known(world, number)
    world.catalog.season = season


@given(parsers.parse("тривалість за TMDB {minutes:d} хвилин"))
def runtime(world: World, minutes: int) -> None:
    world.catalog.runtime = minutes
    world.catalog.episodes = 8


@given(
    parsers.parse(
        'каталог листа — Jellyfin з фільмом {number:d} "{ua}" / "{en}" року {year:d} і Wikidata'
    )
)
def real_catalog(
    monkeypatch: pytest.MonkeyPatch,
    world: World,
    number: int,
    ua: str,
    en: str,
    year: int,
) -> None:
    world.works[number] = Work("movie", WorkDetails(ua=ua, en=en, year=year))
    world.jellyfin.works.append(
        JellyfinWork(
            kind="movie", tmdb_id=number, names={"uk": ua, "en": en}, year=year
        )
    )

    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Any:
        wikidata = request.full_url.startswith(WIKIDATA_URL)
        fake: Any = world.wikidata if wikidata else world.jellyfin
        return fake.urlopen(request, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    world.catalog.real = JellyfinCatalog(
        base_url=BASE_URL,
        api_key=API_KEY,
        timeout=1,
        wikidata=WikidataRuntimes(base_url=WIKIDATA_URL, timeout=1),
        tvmaze=TvmazeShows(base_url="http://tvmaze.test", timeout=1),
    )


@given(
    parsers.parse(
        "Wikidata листа знає тривалість фільму {number:d}: {minutes:d} хвилин"
    )
)
def wikidata_runtime(world: World, number: int, minutes: int) -> None:
    world.wikidata.minutes[f"tt{number}"] = minutes


@given(parsers.parse("Jellyfin листа не знає IMDb-id фільму {number:d}"))
def no_imdb_id(world: World, number: int) -> None:
    next(w for w in world.jellyfin.works if w.tmdb_id == number).ids = {}


@given(parsers.parse("Jellyfin листа дізнався IMDb-id фільму {number:d}"))
def imdb_id_known(world: World, number: int) -> None:
    next(w for w in world.jellyfin.works if w.tmdb_id == number).ids = None


@given("Wikidata листа не відповідає")
def wikidata_silent(world: World) -> None:
    world.wikidata.silent = True


@given("Wikidata листа знову відповідає")
def wikidata_answers(world: World) -> None:
    world.wikidata.silent = False


@given("Jellyfin листа не відповідає")
def jellyfin_down(world: World) -> None:
    world.jellyfin.down = True


@given("Jellyfin листа знову відповідає")
def jellyfin_up(world: World) -> None:
    world.jellyfin.down = False


@given(parsers.parse("найновішим сезоном став {season:d}"))
@when(parsers.parse("найновішим сезоном став {season:d}"))
def new_season(world: World, season: int) -> None:
    world.catalog.season = season


@given("TMDB недоступний для листа")
def tmdb_down(world: World) -> None:
    world.catalog.down = True


def _known(world: World, number: int) -> None:
    """Каталог знає твір за його українською назвою; постер — `<id>.jpg`."""
    work = world.works[number]
    world.catalog.works[number] = work.details
    world.catalog.matches[(work.details.ua, other_language(work.details.ua))] = (
        TitleMatch(
            tmdb_id=number,
            kind=work.kind,
            title=work.details.ua,
            poster=f"{POSTER}/{number}.jpg",
            year=work.details.year,
        )
    )


def _wait_on(
    portal: BlockingPortal,
    world: World,
    person: str,
    query: str,
    later: timedelta = timedelta(0),
) -> None:
    """Збережений результат пошуку й натиснута під ним «⏳ Чекати»."""
    record = SearchRecord(
        id=world.ids.new(),
        query=query,
        created_at=world.clock.now(),
        message_id="m0",
        rows=(),
        match=None,
    )

    async def save() -> None:
        async with world.uow() as tx:
            await tx.searches.save(record)
            await tx.commit()

    portal.call(save)
    world.clock.advance(later)
    data = {"action": "wait", "search": record.id.hex}
    portal.call(world.clicks().execute, ChatPerson(person), data)


def _wait_work(
    portal: BlockingPortal,
    world: World,
    person: str,
    number: int,
    later: timedelta = timedelta(0),
) -> None:
    """«Чекати» і одразу «Так» на питанні, якщо воно прийшло."""
    work = world.works[number]
    world.catalog.work = work.details
    _wait_on(portal, world, person, work.details.ua, later)
    last = world.messenger.sent[-1]
    if "Так" in _labels(last):
        _press(portal, world, person, last, "Так")


@given(parsers.parse('людина "{person}" тисне «Чекати» на творі {number:d}'))
@when(parsers.parse('людина "{person}" тисне «Чекати» на творі {number:d}'))
def waits(portal: BlockingPortal, world: World, person: str, number: int) -> None:
    _wait_work(portal, world, person, number)


@when(
    parsers.parse(
        'людина "{person}" тисне «Чекати» на творі {number:d} через {hours:d} годин після пошуку'
    )
)
def waits_late(
    portal: BlockingPortal, world: World, person: str, number: int, hours: int
) -> None:
    _wait_work(portal, world, person, number, timedelta(hours=hours))


@when(
    parsers.parse(
        'людина "{person}" тисне «Чекати» на пошуку "{query}", якого TMDB не знає'
    )
)
def waits_unknown(
    portal: BlockingPortal, world: World, person: str, query: str
) -> None:
    _wait_on(portal, world, person, query)


@given(parsers.parse("у твору {number:d} нема постера"))
def no_poster(world: World, number: int) -> None:
    key = next(k for k, m in world.catalog.matches.items() if m.tmdb_id == number)
    world.catalog.matches[key] = replace(world.catalog.matches[key], poster=None)


@given(parsers.parse('каталог на запит "{query}" дає:'))
def catalog_options(world: World, query: str, datatable: list[list[str]]) -> None:
    found = [
        TitleMatch(
            tmdb_id=int(number),
            kind="movie" if kind == "movie" else "tv",
            title=name,
            year=int(year),
        )
        for number, kind, name, year in datatable[1:]
    ]
    world.catalog.options[(query, other_language(query))] = found
    for match in found:
        world.catalog.works[match.tmdb_id] = WorkDetails(
            ua=match.title, year=match.year
        )


@when(parsers.parse('людина "{person}" тисне «Чекати» на запиті "{query}"'))
def waits_query(portal: BlockingPortal, world: World, person: str, query: str) -> None:
    _wait_on(portal, world, person, query)


@then(parsers.parse('питання з постером "{poster}"'))
def question_poster(world: World, poster: str) -> None:
    assert world.messenger.sent[-1].image == poster


@then("питання без постера")
def question_without_poster(world: World) -> None:
    assert world.messenger.sent[-1].buttons
    assert world.messenger.sent[-1].image is None


@given(parsers.parse("в листі чекають {count:d} фільмів"))
def many(portal: BlockingPortal, world: World, count: int) -> None:
    for number in range(100, 100 + count):
        details = WorkDetails(ua=f"Фільм {number}", year=2020)
        world.works[number] = Work("movie", details)
        _known(world, number)
        _wait_work(portal, world, "1002", number)
    assert len(_entries(portal, world)) == count


@given(parsers.parse('людина "{person}" пише в лист "{message}"'))
@when(parsers.parse('людина "{person}" пише в лист "{message}"'))
def writes(portal: BlockingPortal, world: World, person: str, message: str) -> None:
    portal.call(world.chat().execute, ChatPerson(person), message)


@given(parsers.parse('людина "{person}" тисне в листі "{label}"'))
@when(parsers.parse('людина "{person}" тисне в листі "{label}"'))
def presses(portal: BlockingPortal, world: World, person: str, label: str) -> None:
    message = next(
        (m for m in reversed(world.messenger.sent) if label in _labels(m)), None
    )
    assert message is not None, f"кнопки {label} нема"
    _press(portal, world, person, message, label)


@when(parsers.parse('людина "{person}" тисне кнопку "{label}" попереднього списку'))
def presses_old(portal: BlockingPortal, world: World, person: str, label: str) -> None:
    message = next((m for m in world.messenger.sent if label in _labels(m)), None)
    assert message is not None, f"кнопки {label} нема"
    _press(portal, world, person, message, label)


@when(parsers.parse('людина "{person}" тисне в листі "{label}" того ж повідомлення'))
def presses_same(portal: BlockingPortal, world: World, person: str, label: str) -> None:
    assert _offers(world), "повідомлення про роздачу нема"
    _press(portal, world, person, _offers(world)[-1], label)


@when(
    parsers.parse('людина "{person}" тисне "{label}" першого повідомлення про роздачу')
)
def presses_first(
    portal: BlockingPortal, world: World, person: str, label: str
) -> None:
    assert _offers(world), "повідомлення про роздачу нема"
    _press(portal, world, person, _offers(world)[0], label)


@then("у листі:")
def listed(portal: BlockingPortal, world: World, datatable: list[list[str]]) -> None:
    got = [
        [
            e.kind,
            e.ua,
            e.en,
            str(e.year),
            "-" if e.season is None else str(e.season),
        ]
        for e in _entries(portal, world)
    ]
    assert got == datatable[1:]


@then(parsers.parse("в листі {count:d} тайтл"))
def size(portal: BlockingPortal, world: World, count: int) -> None:
    assert len(_entries(portal, world)) == count


@given("в кабінеті Dolby Vision телевізора вимкнено")
def cabinet_dv_off(portal: BlockingPortal, world: World) -> None:
    portal.call(world.desk.change, {"tv_dolby_vision": False})


@given(parsers.parse("в кабінеті найбільший бітрейт телевізора {mbps:d} Мбіт/с"))
def cabinet_mbps(portal: BlockingPortal, world: World, mbps: int) -> None:
    portal.call(world.desk.change, {"tv_max_mbps": mbps})


@given(parsers.re(r"в кабінеті мови пошуку (?P<codes>.+)$"))
def cabinet_languages(portal: BlockingPortal, world: World, codes: str) -> None:
    languages = [code.strip().strip('"') for code in codes.split(",")]
    portal.call(world.desk.change, {"languages": languages})


@given(parsers.parse('в кабінеті найнижча якість "{quality}"'))
def cabinet_min_quality(portal: BlockingPortal, world: World, quality: str) -> None:
    portal.call(world.desk.change, {"min_quality": quality})


@given("в кабінеті екранки ввімкнено")
def cabinet_screeners_on(portal: BlockingPortal, world: World) -> None:
    portal.call(world.desk.change, {"screeners": True})


@when("виклики читання файлів листа забуто")
def forget_reads(world: World) -> None:
    world.probe.calls.clear()


@then("жодного файлу листа не перевірено")
def nothing_probed(world: World) -> None:
    assert world.probe.calls == []


@given(parsers.parse('у файлах листа мова доріжки "{language}"'))
def wait_file_language(world: World, language: str) -> None:
    world.probe.audio_language = language


@then(parsers.parse('текст повідомлення містить "{fragment}"'))
def text_has(world: World, fragment: str) -> None:
    assert world.messenger.sent, "повідомлень нема"
    assert fragment.replace("\\n", "\n") in world.messenger.sent[-1].text


@then(parsers.parse('текст повідомлення не містить "{fragment}"'))
def text_lacks(world: World, fragment: str) -> None:
    assert world.messenger.sent, "повідомлень нема"
    assert fragment.replace("\\n", "\n") not in world.messenger.sent[-1].text


@then(parsers.parse('надіслано повідомлення "{title}" з текстом "{body}"'))
def sent(world: World, title: str, body: str) -> None:
    assert world.messenger.sent, "повідомлень нема"
    last = world.messenger.sent[-1]
    assert (last.title, last.text) == (title, body.replace("\\n", "\n"))


@then(parsers.re(r"кнопки повідомлення: (?P<labels>.+)$"))
def buttons(world: World, labels: str) -> None:
    assert world.messenger.sent, "повідомлень нема"
    assert _labels(world.messenger.sent[-1]) == _quoted(labels)


@then(parsers.parse('кнопок {count:d}, а текст закінчується "{tail}"'))
def capped(world: World, count: int, tail: str) -> None:
    last = world.messenger.sent[-1]
    assert len(_labels(last)) == count
    assert last.text.endswith(tail)


# --- перевірка за розкладом ---


@given(parsers.parse('для "{query}" є роздачі:'))
@when(parsers.parse('для "{query}" є роздачі:'))
def releases(world: World, query: str, datatable: list[list[str]]) -> None:
    world.index.releases[query] = [
        FoundRelease(
            title=name,
            indexer="Toloka",
            link=link,
            info_hash=info_hash_of(link),
            seeders=100,
            size=10 * GB,
            # Prowlarr завжди називає категорію: без неї серіал не впізнати.
            category=5000 if " S0" in name else 2000,
        )
        for name, link in datatable[1:]
    ]


@given(parsers.re(r"файли роздач (?P<links>.+) перекодовуватиме$"))
def transcodes(world: World, links: str) -> None:
    world.probe.av1 = {info_hash_of(link) for link in _quoted(links)}


@given(parsers.re(r"файли роздач (?P<links>.+) гальмуватимуть$"))
def slow_files(world: World, links: str) -> None:
    world.probe.slow = {info_hash_of(link) for link in _quoted(links)}


@given("ffprobe не читає файли")
def probe_fails(world: World) -> None:
    world.probe.failing = True


@given(parsers.re(r"ffprobe не читає файли роздач (?P<links>.+)$"))
def probe_fails_for(world: World, links: str) -> None:
    world.probe.unreadable = {info_hash_of(link) for link in _quoted(links)}


@given(parsers.parse('у файлі роздачі "{link}" мова доріжки "{language}"'))
def wait_file_language_of(world: World, link: str, language: str) -> None:
    world.probe.audio_languages[info_hash_of(link)] = (language,)


@given(parsers.parse('у файлі роздачі "{link}" доріжка без мови й без назви'))
def wait_file_track_without_language(world: World, link: str) -> None:
    world.probe.audio_languages[info_hash_of(link)] = (None,)
    world.probe.audio_titles[info_hash_of(link)] = None


@given(parsers.parse('файл роздачі "{link}" не читається лише першого разу'))
def probe_fails_once(world: World, link: str) -> None:
    target = info_hash_of(link)
    world.probe.unreadable.add(target)
    seen: list[str] = []

    async def read_again() -> None:
        if target in world.probe.calls[-1][0]:
            if seen:
                world.probe.unreadable.discard(target)
            seen.append(target)

    world.probe.on_probe = read_again


@given(parsers.parse('для "{query}" сідів у роздачах стало {seeders:d}'))
def more_seeders(world: World, query: str, seeders: int) -> None:
    world.index.releases[query] = [
        replace(release, seeders=seeders) for release in world.index.releases[query]
    ]


@given("в листі є тайтл, про 1080p WEB-DL якого вже повідомляли до оновлення")
def notified_before_update(portal: BlockingPortal, world: World) -> None:
    async def save() -> None:
        async with world.uow() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=world.ids.new(),
                    kind="movie",
                    tmdb_id=11,
                    ua="Дюна",
                    en="Dune",
                    year=2021,
                    season=None,
                    added_at=world.clock.now(),
                    # Ключ старої версії: [звичайна, HDR, роздільність, джерело, укр. озвучка].
                    notified=(1, 0, 2, 1, 0),
                )
            )
            await tx.commit()

    portal.call(save)


@when(parsers.parse('людина шукає "{query}", поки перевірки листа йдуть'))
def search_meanwhile(portal: BlockingPortal, world: World, query: str) -> None:
    payload = {"query": query, "search_id": world.ids.new().hex, "user_id": None}
    portal.call(world.run_search().execute, payload)


@given("ffprobe знову читає файли")
def probe_works(world: World) -> None:
    world.probe.failing = False
    world.probe.unreadable = set()


@given("Prowlarr для листа недоступний")
def index_down(world: World) -> None:
    world.index.down = True


@given("чат недоступний")
def chat_down(world: World) -> None:
    world.messenger.unavailable = True


@given("чат знову доступний")
def chat_up(world: World) -> None:
    world.messenger.unavailable = False


def _scan(portal: BlockingPortal, world: World) -> list[Job]:
    """Наступного дня: планова задача й усі перевірки тайтлів, які вона поставила."""
    world.clock.advance(timedelta(days=1))
    portal.call(world.scan().execute, {})
    world.clock.advance(timedelta(hours=2))
    world.check_jobs = _jobs(portal, world, WAIT_CHECK_JOB)
    return world.check_jobs


@given("настає час перевірки")
@when("настає час перевірки")
def check_time(portal: BlockingPortal, world: World) -> None:
    """Тайтли шукаються, а їхні перевірки роздач і надсилання виконуються до кінця."""
    jobs = _scan(portal, world)
    assert jobs, "перевірок тайтлів нема в черзі"
    for job in jobs:
        portal.call(world.check_waiting().execute, job.payload)
    _finish_checks(portal, world)


@when("перевірка тайтла починається, але не завершується")
@given("перевірка тайтла починається, але не завершується")
def check_starts(portal: BlockingPortal, world: World) -> None:
    jobs = _scan(portal, world)
    assert jobs, "перевірок тайтлів нема в черзі"
    for job in jobs:
        portal.call(world.check_waiting().execute, job.payload)


@when("настає наступний час перевірки, а попередня ще триває")
def next_time(portal: BlockingPortal, world: World) -> None:
    """Та сама задача тайтла від наступного слота розкладу."""
    world.clock.advance(timedelta(hours=9))
    for job in world.check_jobs:
        portal.call(world.check_waiting().execute, job.payload)


@when("slate перезапускається, а задача перевірки тайтла приходить знову")
def restart(portal: BlockingPortal, world: World) -> None:
    """Стан живе лише в базі й черзі: воркер після запуску бере те саме."""
    for job in world.check_jobs:
        portal.call(world.check_waiting().execute, job.payload)


@when(parsers.parse("виконується {count:d} задач перевірки роздач"))
def some_checks(portal: BlockingPortal, world: World, count: int) -> None:
    _finish_checks(portal, world, limit=count)


@when("виконуються перевірки роздач і надсилання листа")
def finish(portal: BlockingPortal, world: World) -> None:
    _finish_checks(portal, world)


@when("задача надсилання листа приходить ще раз")
def deliver_again(portal: BlockingPortal, world: World) -> None:
    assert world.deliveries, "надсилання листа ще не було"
    portal.call(world.deliver_wait().execute, world.deliveries[-1].payload)


@then("перевірка тайтла завершується помилкою")
def check_fails(portal: BlockingPortal, world: World) -> None:
    jobs = _scan(portal, world)
    assert jobs, "перевірок тайтлів нема в черзі"
    failure: Exception | None = None

    async def run() -> None:
        await world.check_waiting().execute(jobs[0].payload)

    try:
        portal.call(run)
        _finish_checks(portal, world)
    except Exception as error:
        failure = error
    assert failure is not None, "перевірка тайтла пройшла без помилки"
    assert re.search(r"Prowlarr|канал", str(failure)), repr(failure)


@given("планова задача листа виконується")
def scan_once(portal: BlockingPortal, world: World) -> None:
    portal.call(world.scan().execute, {})


@when("планова задача листа виконується двічі")
def scan_twice(portal: BlockingPortal, world: World) -> None:
    portal.call(world.scan().execute, {})
    portal.call(world.scan().execute, {})


@when("виконуються перевірки тайтлів")
def run_checks(portal: BlockingPortal, world: World) -> None:
    world.clock.advance(timedelta(hours=2))
    jobs = _jobs(portal, world, WAIT_CHECK_JOB)
    assert jobs, "перевірок тайтлів нема в черзі"
    for job in jobs:
        portal.call(world.check_waiting().execute, job.payload)
    _finish_checks(portal, world)


@then(
    parsers.parse(
        "тайтли перевіряються окремими задачами з проміжком {minutes:d} хвилин: {count:d}"
    )
)
def spaced(portal: BlockingPortal, world: World, minutes: int, count: int) -> None:
    for number in range(count):
        jobs = _jobs(portal, world, WAIT_CHECK_JOB)
        assert len(jobs) == 1, f"перевірка {number + 1}"
        world.clock.advance(timedelta(minutes=minutes))
    assert _jobs(portal, world, WAIT_CHECK_JOB) == []


@when(parsers.parse("воркер звіряє розклад о {times} за UTC"))
def ticks(portal: BlockingPortal, world: World, times: str) -> None:
    scheduler = ConfiguredScheduler(
        settings=FixedSettings(),
        queue=world.queue,
        clock=world.clock,
        grace=timedelta(minutes=10),
    )
    for stamp in times.split(", "):
        hour, minute = map(int, stamp.split(":"))
        moment = datetime(2026, 1, 2, hour, minute, tzinfo=UTC)
        world.clock.advance(moment - world.clock.now())
        portal.call(scheduler.tick)


@then(parsers.parse("в черзі {count:d} задачі перевірки листа"))
def scheduled(portal: BlockingPortal, world: World, count: int) -> None:
    assert len(_jobs(portal, world, WAIT_SCAN_JOB)) == count


@then(parsers.parse("повідомлень про роздачу {count:d}"))
def offers_count(world: World, count: int) -> None:
    assert len(_offers(world)) == count


@then(parsers.re(r"повідомлення про роздачу тегають: (?P<people>.+)$"))
def offers_tag(portal: BlockingPortal, world: World, people: str) -> None:
    chats = _chats(portal, world)
    got = [chats.get(str(m.mention), "ніхто") for m in _offers(world)]
    assert got == _quoted(people)


@then(parsers.re(r"Prowlarr для листа спитано про (?P<queries>.+)$"))
def asked(world: World, queries: str) -> None:
    assert world.index.queries == _quoted(queries)


@then("Prowlarr для листа не питали")
def not_asked(world: World) -> None:
    assert world.index.queries == []


@then(parsers.re(r"перевірено файли: (?P<links>.+)$"))
def probed(world: World, links: str) -> None:
    hashes = [info_hash_of(link) for link in _quoted(links)]
    read = [url for url, _ in world.probe.calls]
    assert len(read) == len(hashes)
    assert all(h in url for h, url in zip(hashes, read, strict=True))


def _probed_links(world: World) -> set[str]:
    urls = [url for url, _ in world.probe.calls]
    links = {r.link for found in world.index.releases.values() for r in found}
    return {link for link in links if any(info_hash_of(link) in url for url in urls)}


@then(parsers.re(r"перевірено лише ці файли \(в будь-якому порядку\): (?P<links>.+)$"))
def probed_only(world: World, links: str) -> None:
    assert _probed_links(world) == set(_quoted(links))


@then(parsers.re(r"перевірено щонайменше ці файли: (?P<links>.+)$"))
def probed_at_least(world: World, links: str) -> None:
    assert set(_quoted(links)) <= _probed_links(world)


@then(parsers.parse('першим перевірено файл "{link}"'))
def probed_first(world: World, link: str) -> None:
    assert world.probe.calls, "жодного файлу не перевірено"
    assert info_hash_of(link) in world.probe.calls[0][0]


# --- кнопки ---


@given("TorrServer для листа недоступний")
def streamer_down(world: World) -> None:
    world.streamer.down = True


@given("TorrServer для листа знову доступний")
def streamer_up(world: World) -> None:
    world.streamer.down = False


@given(parsers.parse("на диску листа вільно {size:d} ГБ"))
def free_space(world: World, size: int) -> None:
    world.downloads.free = size * GB


@given("воркер виконує замовлене з листа")
@when("воркер виконує замовлене з листа")
def run_ordered(portal: BlockingPortal, world: World) -> None:
    jobs = _jobs(portal, world, STREAM_JOB, DOWNLOAD_JOB)
    assert len(jobs) == 1, "замовлення нема в черзі"
    world.ordered.append(jobs[0])
    _run_order(portal, world, jobs[0])


def _run_order(portal: BlockingPortal, world: World, job: Job) -> None:
    jobs = [job]
    root = world.strm_root
    done = world.auto_done()
    fulfilled = FulfilWait(uow=world.uow, done=done)
    works = LinkWork(uow=world.uow, ids=world.ids, queue=world.queue)
    run: Callable[..., object]
    if jobs[0].kind == STREAM_JOB:
        run = StreamRelease(
            searches=world.uow,
            viewing=world.uow,
            messenger=world.messenger,
            queue=world.queue,
            clock=world.clock,
            catalog=world.catalog,
            streamer=world.streamer,
            library=FilesystemStrmLibrary(str(root)),
            stream_base="http://tv.lan:8090",
            media_server=world.media,
            series=RegisterSeries(
                uow=world.uow,
                catalog=world.catalog,
                clock=world.clock,
                settings=FixedSettings(),
            ),
            fulfilled=fulfilled,
            failed=done.failed,
            works=works,
            one_version=world.one_version(),
        ).execute
    else:
        run = DownloadRelease(
            searches=world.uow,
            viewing=world.uow,
            messenger=world.messenger,
            queue=world.queue,
            clock=world.clock,
            catalog=world.catalog,
            streamer=world.streamer,
            downloads=world.downloads,
            **limit_profile(),
            fulfilled=fulfilled,
            failed=done.failed,
            works=works,
        ).execute
    portal.call(run, jobs[0].payload)


@given(parsers.parse('у роздачах листа лежить файл "{path}"'))
@when(parsers.parse('у роздачах листа лежить файл "{path}"'))
def listed_file(world: World, path: str) -> None:
    world.streamer.file_list = [TorrentFile(1, GB, path)]


@then("з листа нічого не додано")
def nothing_added(world: World) -> None:
    assert world.downloads.added == []
    assert world.streamer.torrents == {}
    assert not list((world.root / "strm").rglob("*.strm"))


@then("з листа нічого не замовлено")
def nothing_ordered(portal: BlockingPortal, world: World) -> None:
    assert _jobs(portal, world, STREAM_JOB, DOWNLOAD_JOB) == []


@then(parsers.parse("з листа замовлено рівно {count:d}"))
def ordered_count(portal: BlockingPortal, world: World, count: int) -> None:
    assert len(_jobs(portal, world, STREAM_JOB, DOWNLOAD_JOB)) == count


@then(parsers.parse('у теці .strm листа є "{path}"'))
def strm_written(world: World, path: str) -> None:
    assert (world.root / "strm" / path).is_file()


@then(parsers.parse('в історії людини "{person}" є "{title}"'))
def history(
    portal: BlockingPortal, engine: AsyncEngine, person: str, title: str
) -> None:
    async def read() -> list[tuple[str, str]]:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT u.chat_user_id, v.title FROM views v "
                    "JOIN telegram_users u ON u.user_id = v.user_id"
                )
            )
            return [(row.chat_user_id, row.title) for row in rows]

    assert portal.call(read) == [(person, title)]


@then(parsers.parse('роздачу "{link}" додано на скачування'))
def downloading(world: World, link: str) -> None:
    assert [h for h, _, _ in world.downloads.added] == [info_hash_of(link)]


# --- автор запису ---


def _chats(portal: BlockingPortal, world: World) -> dict[str, str]:
    """Id користувача → id у чаті."""

    async def read() -> dict[str, str]:
        async with world.uow() as tx:
            found = {}
            for chat in ("1001", "1002"):
                user = await tx.users.find_by_chat_user_id(ChatUserId(chat))
                assert user is not None
                found[str(user.id)] = chat
            return found

    return portal.call(read)


@then(parsers.re(r"автори листа: (?P<authors>.+)$"))
def wait_authors(portal: BlockingPortal, world: World, authors: str) -> None:
    chats = _chats(portal, world)
    got = {e.ua: chats.get(str(e.user_id), "ніхто") for e in _entries(portal, world)}
    assert got == dict(re.findall(r'"([^"]+)" — "([^"]+)"', authors))


@then(parsers.parse('пошук із кнопки листа належить "{person}"'))
def ordered_search_author(
    portal: BlockingPortal, world: World, engine: AsyncEngine, person: str
) -> None:
    async def read() -> list[str]:
        async with engine.connect() as conn:
            ids = await conn.execute(
                text(
                    "SELECT id FROM searches "
                    "WHERE jsonb_array_length(data -> 'rows') > 0 "
                    "AND data ->> 'wait_id' IS NULL"
                )
            )
            found = [row.id for row in ids]
        async with world.uow() as tx:
            records = [await tx.searches.get(i) for i in found]
        return [str(r.user_id) for r in records if r is not None]

    chats = _chats(portal, world)
    assert [chats.get(u, "ніхто") for u in portal.call(read)] == [person]


@given("в листі є тайтл, доданий до появи авторів")
def legacy_entry(portal: BlockingPortal, world: World) -> None:
    async def save() -> None:
        async with world.uow() as tx:
            await tx.waitlist.add(
                WaitEntry(
                    id=world.ids.new(),
                    kind="movie",
                    tmdb_id=11,
                    ua="Дюна",
                    en="Dune",
                    year=2021,
                    season=None,
                    added_at=world.clock.now(),
                )
            )
            await tx.commit()

    portal.call(save)


@when("ставляться задачі перевірки листа", target_fixture="check_jobs")
def scans(portal: BlockingPortal, world: World) -> list[Job]:
    portal.call(world.scan().execute, {})
    return _jobs(portal, world, WAIT_CHECK_JOB)


@then(parsers.re(r"задачі перевірки листа несуть авторів: (?P<people>.+)$"))
def check_authors(
    portal: BlockingPortal, world: World, check_jobs: list[Job], people: str
) -> None:
    chats = _chats(portal, world)
    got = []
    for job in check_jobs:
        assert "user_id" in job.payload, "у задачі перевірки нема user_id"
        author = job.payload["user_id"]
        got.append("ніхто" if author is None else chats[str(author)])
    assert got == _quoted(people)


# --- умови запису, ручна перевірка, зміни й збої посеред перевірки ---

_CATEGORIES = {
    "роздільності": "resolutions",
    "діапазони": "ranges",
    "джерела": "sources",
    "мови": "languages",
}


def _wanted(spec: str, current: Conditions) -> Conditions:
    """«роздільності 4K; діапазони SDR, HDR; мови uk; автододавання вимкнено» — зміни до наявних умов."""
    fields: dict[str, Any] = {}
    for part in (p.strip() for p in spec.split(";")):
        if part.startswith("автододавання"):
            fields["auto_add"] = part.endswith("увімкнено")
            continue
        name, _, values = part.partition(" ")
        fields[_CATEGORIES[name]] = tuple(v.strip() for v in values.split(","))
    return replace(current, **fields)


def _entry_of(portal: BlockingPortal, world: World, number: int) -> WaitEntry:
    return next(e for e in _entries(portal, world) if e.tmdb_id == number)


@given(parsers.re(r"умови очікування твору (?P<number>\d+): (?P<spec>.+)$"))
def set_conditions(
    portal: BlockingPortal, world: World, number: str, spec: str
) -> None:
    entry = _entry_of(portal, world, int(number))
    changed = replace(
        entry,
        conditions=_wanted(spec, entry.conditions),
        version=entry.version + 1,
    )

    async def save() -> None:
        async with world.uow() as tx:
            await tx.waitlist.change(changed)
            await tx.commit()

    portal.call(save)


@given(parsers.re(r"людина змінює умови твору (?P<number>\d+): (?P<spec>.+)$"))
@when(parsers.re(r"людина змінює умови твору (?P<number>\d+): (?P<spec>.+)$"))
def change_conditions(
    portal: BlockingPortal, world: World, number: str, spec: str
) -> None:
    entry = _entry_of(portal, world, int(number))

    async def change() -> None:
        await world.wait_desk().change_conditions(
            entry.id,
            version=entry.version,
            wanted=_wanted(spec, entry.conditions),
        )

    portal.call(change)


@when(parsers.parse("людина тисне «Перевірити зараз» для твору {number:d}"))
def check_now(portal: BlockingPortal, world: World, number: int) -> None:
    entry = _entry_of(portal, world, number)
    portal.call(world.check_now().execute, entry.id)


@when("виконуються задачі перевірки тайтлів, які вже можна")
def run_ready_checks(portal: BlockingPortal, world: World) -> None:
    """Без очікування: лише те, що вже стоїть у черзі на цю мить."""
    jobs = _jobs(portal, world, WAIT_CHECK_JOB)
    assert jobs, "готових перевірок тайтлів нема в черзі"
    world.check_jobs = jobs
    for job in jobs:
        portal.call(world.check_waiting().execute, job.payload)
    _finish_checks(portal, world)


@when("виконуються лише задачі перевірки тайтлів, які вже можна")
def start_ready_checks(portal: BlockingPortal, world: World) -> None:
    """Тайтли шукаються, але перевірки роздач ще не йдуть."""
    jobs = _jobs(portal, world, WAIT_CHECK_JOB)
    assert jobs, "готових перевірок тайтлів нема в черзі"
    world.check_jobs = jobs
    for job in jobs:
        portal.call(world.check_waiting().execute, job.payload)


def _queued(portal: BlockingPortal, world: World) -> list[tuple[str, str, datetime]]:
    """Задачі перевірки тайтлів у черзі: (ключ, id запису, час запуску)."""

    async def read() -> list[tuple[str, str, datetime]]:
        async with world.engine.connect() as conn:
            rows = await conn.execute(
                text(
                    "SELECT unique_key, payload->>'wait_id', run_at FROM jobs "
                    "WHERE kind = :kind AND state = 'queued' ORDER BY id"
                ),
                {"kind": WAIT_CHECK_JOB},
            )
            return [(r[0], r[1], r[2]) for r in rows]

    return portal.call(read)


@then(parsers.parse("перевірка твору {number:d} стоїть у черзі на зараз"))
def queued_now(portal: BlockingPortal, world: World, number: int) -> None:
    entry = _entry_of(portal, world, number)
    mine = [
        q for q in _queued(portal, world) if q[1] == entry.id.hex and ":now" in q[0]
    ]
    assert len(mine) == 1, mine
    assert mine[0][2] <= world.clock.now()


@then(
    parsers.parse(
        "планова перевірка твору {number:d} стоїть у черзі за {minutes:d} хвилин"
    )
)
def queued_scheduled(
    portal: BlockingPortal, world: World, number: int, minutes: int
) -> None:
    entry = _entry_of(portal, world, number)
    mine = [
        q for q in _queued(portal, world) if q[1] == entry.id.hex and ":now" not in q[0]
    ]
    assert len(mine) == 1, mine
    assert mine[0][2] - world.clock.now() == timedelta(minutes=minutes)


def _state(portal: BlockingPortal, world: World, number: int) -> Any:
    entry = _entry_of(portal, world, number)
    return portal.call(world.wait_desk().check_states, [entry])[entry.id]


@then(
    parsers.parse(
        "перевірку твору {number:d} видно як ту, що йде: перевірено {done:d} з {total:d}"
    )
)
def shows_progress(
    portal: BlockingPortal, world: World, number: int, done: int, total: int
) -> None:
    state = _state(portal, world, number)
    assert (state.checking, state.checked, state.total) == (True, done, total)


@then(parsers.parse("перевірку твору {number:d} видно як завершену"))
def shows_finished(portal: BlockingPortal, world: World, number: int) -> None:
    assert _state(portal, world, number).checking is False


@then(parsers.parse("остання перевірка твору {number:d} була щойно"))
def last_check_now(portal: BlockingPortal, world: World, number: int) -> None:
    state = _state(portal, world, number)
    assert state.at == world.clock.now()
    assert state.error == ""


@given(parsers.parse("остання перевірка твору {number:d} ще не відбулась"))
@then(parsers.parse("остання перевірка твору {number:d} ще не відбулась"))
def last_check_never(portal: BlockingPortal, world: World, number: int) -> None:
    assert _state(portal, world, number).at is None


@then(parsers.parse('перевірка твору {number:d} не вдалася: "{reason}"'))
def shows_error(portal: BlockingPortal, world: World, number: int, reason: str) -> None:
    state = _state(portal, world, number)
    assert reason in state.error, state
    assert state.checking is False


@then(parsers.parse("перевірка твору {number:d} без помилки"))
def shows_no_error(portal: BlockingPortal, world: World, number: int) -> None:
    assert _state(portal, world, number).error == ""


@then(parsers.parse("твір {number:d} чекає далі"))
def still_waiting(portal: BlockingPortal, world: World, number: int) -> None:
    entry = _entry_of(portal, world, number)
    assert entry.found is False


@given("Prowlarr для листа знову відповідає")
def index_up(world: World) -> None:
    world.index.down = False


# --- автододавання (SL-187) ---


def _added(world: World) -> list[OutgoingMessage]:
    return [m for m in world.messenger.sent if m.title.endswith(ADDED_END)]


def _no_space(world: World) -> list[OutgoingMessage]:
    return [m for m in world.messenger.sent if m.notice == NoticeKind.NO_SPACE]


@then(parsers.parse("сповіщень про брак місця {count:d}"))
def no_space_count(world: World, count: int) -> None:
    assert len(_no_space(world)) == count


@then(parsers.parse('сповіщення про брак місця: "{text}"'))
def no_space_text(world: World, text: str) -> None:
    assert [m.text for m in _no_space(world)][-1] == text


@given("автододавання листа підключено")
def auto_wired(world: World) -> None:
    world.auto_wired = True


@given(parsers.parse("людина вже додала версію твору {number:d}"))
@when(parsers.parse("людина вже додала версію твору {number:d}"))
def human_version(portal: BlockingPortal, world: World, number: int) -> None:
    """Стрім, який людина поставила сама: запис журналу, привʼязаний до твору."""
    work = world.works[number]
    author = _entry_of(portal, world, number).user_id
    assert author is not None

    async def add() -> None:
        facts = WorkFacts(
            kind=work.kind,
            title=work.details.ua,
            other_title=work.details.en,
            year=work.details.year,
            tmdb_id=number,
        )
        work_id = await LinkWork(
            uow=world.uow, ids=world.ids, queue=world.queue
        ).execute(facts)
        async with world.uow() as tx:
            await tx.viewing.add_view(
                View(
                    id=world.ids.new(),
                    user_id=author,
                    title="Дюна / Dune · 2021 · 1080p",
                    quality="1080p",
                    tracker="Toloka",
                    info_hash=info_hash_of("manual"),
                    watched_at=world.clock.now(),
                    work_id=work_id,
                )
            )
            await tx.commit()

    portal.call(add)


@then(parsers.parse('запис твору {number:d} має стан "{stage}"'))
def stage_is(portal: BlockingPortal, world: World, number: int, stage: str) -> None:
    assert _entry_of(portal, world, number).stage == stage


@then(parsers.parse('запис твору {number:d} додається способом "{method}"'))
def adding_method(
    portal: BlockingPortal, world: World, number: int, method: str
) -> None:
    auto = _entry_of(portal, world, number).auto
    assert auto is not None
    assert auto.method == method


@then(parsers.parse('помилка запису твору {number:d} містить "{fragment}"'))
def auto_error(
    portal: BlockingPortal, world: World, number: int, fragment: str
) -> None:
    auto = _entry_of(portal, world, number).auto
    assert auto is not None
    assert fragment in auto.error, auto


@then(parsers.parse("повідомлень про додане {count:d}"))
def added_count(world: World, count: int) -> None:
    assert len(_added(world)) == count


@then(parsers.parse('текст доданого містить "{fragment}"'))
def added_text(world: World, fragment: str) -> None:
    assert fragment in _added(world)[-1].text


@then(parsers.re(r"кнопки доданого: (?P<labels>.+)$"))
def added_buttons(world: World, labels: str) -> None:
    assert _labels(_added(world)[-1]) == _quoted(labels)


@then("у теці .strm листа нічого нема")
def strm_empty(world: World) -> None:
    assert not list((world.root / "strm").rglob("*.strm"))


@then("з листа нічого не скачується")
def nothing_downloaded(world: World) -> None:
    assert world.downloads.added == []


@given("медіасервер листа не відповідає")
def media_down(world: World) -> None:
    world.media.down = True


@given("медіасервер листа знову відповідає")
def media_up(world: World) -> None:
    world.media.down = False


@when(parsers.parse('скачування завершується з файлом "{path}"'))
@given(parsers.parse('скачування завершується з файлом "{path}"'))
def download_done(world: World, path: str) -> None:
    info_hash = world.downloads.added[-1][0]
    torrent = world.downloads.items[info_hash]
    file = world.downloads_dir / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"video")
    world.downloads.files[info_hash] = [file]
    world.downloads.put(
        info_hash,
        name=torrent.name,
        progress=1.0,
        size=10 * GB,
        content_path=str(file),
    )


@when("воркер перевіряє скачування")
def watch_download(portal: BlockingPortal, world: World) -> None:
    world.clock.advance(timedelta(minutes=1))
    jobs = _jobs(portal, world, READY_JOB)
    assert jobs, "перевірки скачування нема в черзі"
    watch = WatchDownload(
        downloads=world.downloads,
        messenger=world.messenger,
        queue=world.queue,
        clock=world.clock,
        media_server=world.media,
        viewing=world.uow,
        activation=world.auto_done(),
        one_version=world.one_version(),
    )
    for job in jobs:
        world.watched.append(job)
        portal.call(watch.execute, job.payload)


@then("торент скачування прибрано разом з файлами")
def download_removed(world: World) -> None:
    assert [with_files for _, with_files in world.downloads.removed] == [True]
    assert world.downloads.items == {}


@then("торент скачування не чіпали")
def download_untouched(world: World) -> None:
    assert world.downloads.removed == []
    assert len(world.downloads.items) == 1


# --- автозаміна кращою версією (SL-188) ---

STRM_BASE = "http://tv.lan:8090"
_VERSION_FILE = "Dune.2021.mkv"


def _quoted_links(values: str) -> set[str]:
    return {info_hash_of(link) for link in _quoted(values) if link}


def _strm_path(world: World, number: int, title: str) -> tuple[str, ...]:
    work = world.works[number]
    name = f"{work.details.en} ({work.details.year})"
    if work.kind == "movie":
        return ("movies", name, f"{name}.strm")
    season = season_of(title)
    return (
        "shows",
        name,
        f"Season {season:02d}",
        f"{name} - S{season:02d}E01.strm",
    )


def _facts_of(world: World, number: int) -> WorkFacts:
    work = world.works[number]
    return WorkFacts(
        kind=work.kind,
        title=work.details.ua,
        other_title=work.details.en,
        year=work.details.year,
        tmdb_id=number,
    )


def _view_of(
    world: World,
    number: int,
    *,
    author: Any,
    digest: str,
    title: str,
    work_id: Any,
    language: str | None,
    downloaded: bool,
) -> View:
    work = world.works[number]
    series = work.kind == "tv"
    return View(
        id=world.ids.new(),
        user_id=author,
        title=f"{work.details.ua} / {work.details.en} · {work.details.year} · {title}",
        quality=title,
        tracker="Toloka",
        info_hash=digest,
        watched_at=world.clock.now(),
        downloaded=downloaded,
        size=10 * GB if downloaded else 0,
        series=series,
        season=None if downloaded or not series else season_of(title),
        work_id=work_id,
        original_title=title,
        file=FileFacts(audio=(AudioFacts(language=language or "ukr"),)),
    )


_ON_TV = (
    r'на телевізорі є {kind} "(?P<link>[^"]+)" твору (?P<number>\d+): "(?P<title>[^"]+)"'
    r'(?:, мова доріжки "(?P<language>[^"]+)")?$'
)


@given(parsers.re(_ON_TV.format(kind="стрім")))
def stream_on_tv(
    portal: BlockingPortal,
    world: World,
    link: str,
    number: str,
    title: str,
    language: str | None,
) -> None:
    """Стрім, який уже на телевізорі (поставила людина чи лист): `.strm`, торент у TorrServer і запис журналу."""
    digest = info_hash_of(link)
    author = _entry_of(portal, world, int(number)).user_id
    path = _strm_path(world, int(number), title)

    async def add() -> list[str]:
        work_id = await LinkWork(
            uow=world.uow, ids=world.ids, queue=world.queue
        ).execute(_facts_of(world, int(number)))
        library = FilesystemStrmLibrary(str(world.strm_root))
        await library.write(
            [(path, stream_line(STRM_BASE, digest, 1))], replacing=[path[:-1]]
        )
        world.streamer.torrents[digest] = title
        async with world.uow() as tx:
            season = season_of(title) if world.works[int(number)].kind == "tv" else None
            old = await tx.viewing.active_stream_hashes(work_id=work_id, season=season)
            await tx.viewing.replace_streams(old - {digest}, at=world.clock.now())
            await tx.viewing.add_view(
                _view_of(
                    world,
                    int(number),
                    author=author,
                    digest=digest,
                    title=title,
                    work_id=work_id,
                    language=language,
                    downloaded=False,
                )
            )
            await tx.commit()
        return sorted(old - {digest})

    for replaced in portal.call(add):
        world.streamer.torrents.pop(replaced, None)


@given(parsers.re(_ON_TV.format(kind="скачане")))
def download_on_tv(
    portal: BlockingPortal,
    world: World,
    link: str,
    number: str,
    title: str,
    language: str | None,
) -> None:
    """Скачане, яке вже на телевізорі: торент у qBittorrent, файл у теці скачувань і запис журналу."""
    digest = info_hash_of(link)
    author = _entry_of(portal, world, int(number)).user_id
    work = world.works[int(number)]
    file = (
        world.downloads_dir
        / "movies"
        / f"{work.details.en} ({work.details.year})"
        / _VERSION_FILE
    )
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"video")
    world.downloads.files[digest] = [file]
    world.downloads.put(
        digest, name=title, progress=1.0, size=10 * GB, content_path=str(file)
    )

    async def add() -> None:
        work_id = await LinkWork(
            uow=world.uow, ids=world.ids, queue=world.queue
        ).execute(_facts_of(world, int(number)))
        async with world.uow() as tx:
            await tx.viewing.add_view(
                _view_of(
                    world,
                    int(number),
                    author=author,
                    digest=digest,
                    title=title,
                    work_id=work_id,
                    language=language,
                    downloaded=True,
                )
            )
            await tx.commit()

    portal.call(add)


@given(parsers.parse('Jellyfin листа бачить роздачу "{link}"'))
def jellyfin_sees(world: World, link: str) -> None:
    world.playback.seen[info_hash_of(link)] = Found("item", "item")


@given("Jellyfin листа бачить лише стару версію твору 11")
def jellyfin_sees_only_old(world: World) -> None:
    """Справжній Jellyfin за TMDB id знаходить стару версію того ж твору."""
    world.playback.by_tmdb[11] = Found("old", "old")


@given(parsers.parse('Jellyfin листа бачить скачаний файл "{name}"'))
def jellyfin_sees_file(world: World, name: str) -> None:
    world.playback.folders[name] = Found("item", "item")


@given(parsers.parse('файл "{name}" зараз дивляться'))
def playing(world: World, name: str) -> None:
    world.media.playing.add(name)


@given(parsers.parse('файл "{name}" більше не дивляться'))
def stopped_playing(world: World, name: str) -> None:
    world.media.playing.discard(name)


@given("qBittorrent листа не відповідає")
def qbittorrent_down(world: World) -> None:
    world.downloads.down = True


@given("qBittorrent листа знову відповідає")
def qbittorrent_up(world: World) -> None:
    world.downloads.down = False


def _run_verify(portal: BlockingPortal, world: World, *, advance: bool) -> int:
    """Перевірка Jellyfin, як її виконує воркер; повертає, скільки задач було."""
    if advance:
        world.clock.advance(timedelta(minutes=5))
    jobs = _jobs(portal, world, WAIT_VERIFY_JOB)
    for job in jobs:
        world.verified.append(job)
        portal.call(world.auto_done().verify, job.payload)
    return len(jobs)


@given("воркер перевіряє, що Jellyfin бачить нову версію")
@when("воркер перевіряє, що Jellyfin бачить нову версію")
def verify_seen(portal: BlockingPortal, world: World) -> None:
    assert _run_verify(portal, world, advance=True), "перевірки Jellyfin нема в черзі"


@when("Jellyfin листа так і не бачить нову версію")
def verify_never_seen(portal: BlockingPortal, world: World) -> None:
    for _ in range(100):
        if not _run_verify(portal, world, advance=True):
            return
    raise AssertionError("перевірка Jellyfin не припинилась")


@when("Jellyfin листа так і не бачить скачане")
def download_never_seen(portal: BlockingPortal, world: World) -> None:
    for _ in range(100):
        watch_download(portal, world)
        if world.downloads.removed:
            return
    raise AssertionError("перевірка скачування не припинилась")


@when("slate перезапускається, а замовлення приходить знову")
def order_again(portal: BlockingPortal, world: World) -> None:
    _run_order(portal, world, world.ordered[-1])


@when("slate перезапускається, а перевірка Jellyfin приходить знову")
def verify_again(portal: BlockingPortal, world: World) -> None:
    assert world.verified, "перевірки Jellyfin ще не було"
    portal.call(world.auto_done().verify, world.verified[-1].payload)


@when("slate перезапускається, а перевірка скачування приходить знову")
def watch_again(portal: BlockingPortal, world: World) -> None:
    assert world.watched, "перевірки скачування ще не було"
    watch = WatchDownload(
        downloads=world.downloads,
        messenger=world.messenger,
        queue=world.queue,
        clock=world.clock,
        media_server=world.media,
        viewing=world.uow,
        activation=world.auto_done(),
        one_version=world.one_version(),
    )
    portal.call(watch.execute, world.watched[-1].payload)


@then("в черзі є повтор прибирання старої версії")
def removal_queued(portal: BlockingPortal, world: World) -> None:
    async def count() -> int:
        async with world.engine.connect() as conn:
            result = await conn.execute(
                text("SELECT count(*) FROM jobs WHERE kind = :kind"),
                {"kind": ONE_VERSION_JOB},
            )
            return int(result.scalar_one())

    assert portal.call(count) >= 1


@when("воркер повторює прибирання старої версії")
def removal_again(portal: BlockingPortal, world: World) -> None:
    world.clock.advance(timedelta(minutes=6))
    jobs = _jobs(portal, world, ONE_VERSION_JOB)
    assert jobs, "повтору прибирання нема в черзі"
    for job in jobs:
        portal.call(world.one_version().execute, job.payload)


def _strm_files(world: World) -> list[Path]:
    return sorted(world.strm_root.rglob("*.strm"))


@then(parsers.parse('на телевізорі лише стрім "{link}"'))
def only_stream(world: World, link: str) -> None:
    files = _strm_files(world)
    assert len(files) == 1, files
    assert links_to(files[0].read_text(), info_hash_of(link)), files[0].read_text()


@then(parsers.parse('на телевізорі лише скачане "{link}"'))
def only_download(world: World, link: str) -> None:
    assert _strm_files(world) == []
    assert set(world.downloads.items) == {info_hash_of(link)}
    assert all(p.exists() for p in world.downloads.files[info_hash_of(link)])


@then("скачаного на телевізорі нема")
def no_download(world: World) -> None:
    assert world.downloads.items == {}
    left = [p for p in world.downloads_dir.rglob("*") if p.is_file()]
    assert [p for p in left if not p.name.startswith(".")] == []


@then(parsers.parse('скачане "{link}" ще на телевізорі'))
def download_still(world: World, link: str) -> None:
    assert info_hash_of(link) in world.downloads.items
    assert all(p.exists() for p in world.downloads.files[info_hash_of(link)])


@then(parsers.re(r"у TorrServer листа лише торенти: (?P<links>.*)$"))
def only_torrents(world: World, links: str) -> None:
    assert set(world.streamer.torrents) == _quoted_links(links)


@then(parsers.parse('запис твору {number:d} замінює лише версію "{link}"'))
def replaces_only(portal: BlockingPortal, world: World, number: int, link: str) -> None:
    auto = _entry_of(portal, world, number).auto
    assert auto is not None
    assert set(auto.replaces) == {info_hash_of(link)}


@given(parsers.parse('до версії "{link}" є нотатка "{note}" і перегляд'))
def note_and_view(portal: BlockingPortal, world: World, link: str, note: str) -> None:
    digest = info_hash_of(link)
    played = world.ids.new()

    async def write() -> None:
        async with world.engine.begin() as conn:
            await conn.execute(
                text("UPDATE views SET note = :note WHERE info_hash = :h"),
                {"note": note, "h": digest},
            )
            await conn.execute(
                text(
                    "INSERT INTO played (id, key, kind, title, played_at, note) "
                    "VALUES (:id, 'k', 'movie', 'Dune', :at, '')"
                ),
                {"id": played, "at": world.clock.now()},
            )
            await conn.execute(
                text(
                    "INSERT INTO played_versions "
                    "(id, played_id, episode, played_at, info_hash, quality, title, downloaded) "
                    "VALUES (:id, :played, 0, :at, :h, '1080p', 'Dune', false)"
                ),
                {
                    "id": world.ids.new(),
                    "played": played,
                    "at": world.clock.now(),
                    "h": digest,
                },
            )

    portal.call(write)


@then(
    parsers.parse('в історії є стара версія "{link}" з нотаткою "{note}" і переглядом')
)
def old_kept(portal: BlockingPortal, world: World, link: str, note: str) -> None:
    digest = info_hash_of(link)

    async def read() -> tuple[list[Any], int]:
        async with world.engine.connect() as conn:
            views = (
                await conn.execute(
                    text("SELECT note, replaced_at FROM views WHERE info_hash = :h"),
                    {"h": digest},
                )
            ).all()
            plays = (
                await conn.execute(
                    text("SELECT count(*) FROM played_versions WHERE info_hash = :h"),
                    {"h": digest},
                )
            ).scalar_one()
            return list(views), int(plays)

    views, plays = portal.call(read)
    assert [v.note for v in views] == [note]
    assert views[0].replaced_at is not None
    assert plays == 1


@then(parsers.parse('в історії є нова версія "{link}"'))
def new_in_history(portal: BlockingPortal, world: World, link: str) -> None:
    async def read() -> list[Any]:
        async with world.engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT replaced_at FROM views WHERE info_hash = :h"),
                {"h": info_hash_of(link)},
            )
            return list(rows)

    rows = portal.call(read)
    assert len(rows) == 1
    assert rows[0].replaced_at is None


@then(parsers.parse('стрім "{link}" лишається на телевізорі'))
def stream_stays(world: World, link: str) -> None:
    digest = info_hash_of(link)
    assert any(links_to(f.read_text(), digest) for f in _strm_files(world))
    assert digest in world.streamer.torrents


@when("інше прибирання торентів замінених стрімів спрацьовує")
def other_cleanup(portal: BlockingPortal, world: World) -> None:
    """`stream_cleanup` від іншого стріму, поки заміна ще не перевірена."""
    cleanup = StreamCleanup(
        viewing=world.uow,
        streamer=world.streamer,
        library=FilesystemStrmLibrary(str(world.strm_root)),
    )
    portal.call(cleanup)


@when("воркер прибирає торенти замінених стрімів")
def clean_replaced(portal: BlockingPortal, world: World) -> None:
    """Задача `stream_cleanup`, яку ставить заміна скачаним: `.strm` старого вже прибрано, торент ще в TorrServer."""
    world.clock.advance(timedelta(minutes=2))
    cleanup = StreamCleanup(
        viewing=world.uow,
        streamer=world.streamer,
        library=FilesystemStrmLibrary(str(world.strm_root)),
    )
    assert _jobs(portal, world, STREAM_CLEANUP_JOB), "прибирання нема в черзі"
    assert portal.call(cleanup)
