"""Кроки для features/search_*.feature."""

import asyncio
import contextlib
import functools
import json
import logging
import os
import time as time_module
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.board.title import BuildTitle, TitleCard
from application.board.wall import BuildWall
from application.chat.commands import FIND_BUTTON
from application.chat.find_question import FindQuestion
from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.download.add import DOWNLOAD_JOB
from application.download.remove import DownloadClicks, mark_files
from application.download.space import SpaceLeft
from application.download.watch import CHECK_EVERY, READY_JOB, WatchDownload
from application.identity.provision import ProvisionEntry, ProvisionUsers
from application.jobs.processor import JobProcessor
from application.now.remove import NowClicks
from application.now.show import NowList
from application.one_version import ONE_VERSION_JOB, OneVersion
from application.played.record import PlaybackEvent, RecordPlayback
from application.ports.job_queue import Job
from application.ports.media import MovieRuntimes, TitleMatch, WorkDetails
from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    MessengerUnavailable,
    NoticeKind,
    OutgoingMessage,
    SentMessage,
)
from application.ports.probe import ProbeData, ProbeFailed
from application.ports.searches import SearchRow
from application.ports.torrents import DownloadTorrent, TorrentSource
from application.ports.viewing import SeasonProgress
from application.search import replies
from application.search.check import (
    CHECK_TITLE,
    SEARCH_CHECK_JOB,
    SEARCH_DELIVER_JOB,
    CheckFile,
    SearchCheck,
)
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.progress import SEARCH_PROGRESS_JOB, SearchProgress
from application.search.run import DeliverSearch, RunSearch
from application.search.start import SEARCH_JOB, StartSearch
from application.search.trackers import EnabledTrackers
from application.series.register import RegisterSeries
from application.settings.desk import FixedSettings, SettingsDesk
from application.stream.jobs import STREAM_CLEANUP_JOB
from application.stream.measure import MEASURE_JOB, MeasureSpeed
from application.stream.run import STREAM_JOB, StreamRelease
from application.watched.card import render as render_journal_card
from application.works.link import LinkWork
from application.works.poster import POSTER_JOB, FetchPoster, WorkPoster
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.jobs.retry import RetryPolicy
from domain.releases.download_problem import TorrentState
from domain.releases.file_check import Verdict
from domain.releases.library import TorrentFile
from domain.search.releases import FoundRelease
from domain.works.work import Work as JournalWork
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.runtimes.repository import StoredMovieRuntimes
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.db.viewing.repository import SqlAlchemyViewingRepository
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.downloads import FilesystemDownloadsFolder
from infrastructure.library.strm import FilesystemStrmLibrary
from infrastructure.media.jellyfin_catalog import JellyfinCatalog
from infrastructure.media.tvmaze import TvmazeShows
from infrastructure.media.wikidata import WikidataRuntimes
from infrastructure.remux.ffmpeg import FfmpegFiles
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.jellyfin_catalog import (
    API_KEY,
    BASE_URL,
    FakeJellyfinSearch,
    Work,
)
from tests.support.library import FakeMediaServer
from tests.support.messenger import FakeMessenger
from tests.support.posters import FakePosters
from tests.support.profile import limit_profile, search_profile
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.series import series_list
from tests.support.title_notes import played_notes
from tests.support.torrents import (
    FakeDownloads,
    FakeProbe,
    FakeStreamer,
    info_hash_of,
)
from tests.support.tvmaze import BASE_URL as TVMAZE_URL
from tests.support.tvmaze import FakeTvmaze, Show
from tests.support.waitlist import add_to_waitlist, wait_clicks, wait_list
from tests.support.watched import watched as watched_parts
from tests.support.wikidata import BASE_URL as WIKIDATA_URL
from tests.support.wikidata import FakeWikidata

scenarios(
    "features/one_version_download.feature",
    "features/one_version_confirm.feature",
    "features/one_version_unmatched.feature",
    "features/one_version_failures.feature",
    "features/one_version_holds.feature",
    "features/stream_replace.feature",
    "features/stream_replace_failures.feature",
    "features/search_two_languages.feature",
    "features/search_space.feature",
    "features/search_space_fits.feature",
    "features/search_best_download.feature",
    "features/search_language_list.feature",
    "features/search_min_quality.feature",
    "features/search_screeners.feature",
    "features/search_title_language.feature",
    "features/search_file_language.feature",
    "features/search_trackers.feature",
    "features/search_jellyfin_catalog.feature",
    "features/search_wikidata.feature",
    "features/search_original_wikidata.feature",
    "features/search_original_group.feature",
    "features/search_tvmaze.feature",
    "features/search_romaji.feature",
    "features/search_messages.feature",
    "features/search_failures.feature",
    "features/file_check.feature",
    "features/file_early_fail.feature",
    "features/search_early_finish.feature",
    "features/search_early_finish_all.feature",
    "features/search_number_start.feature",
    "features/search_number_advice.feature",
    "features/search_old_buttons.feature",
    "features/file_advice.feature",
    "features/file_speed.feature",
    "features/file_unknown.feature",
    "features/auto_check.feature",
    "features/stream_torrserver.feature",
    "features/stream_library.feature",
    "features/stream_history.feature",
    "features/journal_release.feature",
    "features/journal_speed.feature",
    "features/download_add.feature",
    "features/series_register.feature",
    "features/search_author.feature",
    "features/server_profile.feature",
    "features/search_films.feature",
    "features/search_series_filter.feature",
    "features/search_doubt.feature",
    "features/parallel_releases.feature",
    "features/search_checked.feature",
    "features/search_unchecked.feature",
    "features/search_resume.feature",
    "features/search_first_result.feature",
    "features/search_first_result_groups.feature",
    "features/search_first_result_clicks.feature",
    "features/search_by_language.feature",
    "features/search_view.feature",
    "features/search_other_options.feature",
    "features/stream_files.feature",
    "features/download_files.feature",
    "features/journal_works.feature",
    "features/journal_works_merge.feature",
    "features/search_second_try.feature",
    "features/search_second_try_guards.feature",
    "features/search_done_mention.feature",
    "features/search_done_mention_kept.feature",
    "features/search_done_mention_race.feature",
    "features/search_progress.feature",
    "features/search_progress_updates.feature",
    "features/search_reuse.feature",
    "features/search_reuse_new.feature",
)

GB = 1024**3


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def messenger() -> FakeMessenger:
    return FakeMessenger()


@pytest.fixture
def index() -> FakeIndex:
    return FakeIndex()


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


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
def owned(streamer: FakeStreamer, downloads: FakeDownloads) -> OwnedLookup:
    return OwnedLookup(streamer=streamer, downloads=downloads)


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch) -> Container:
    """Контейнер із налаштувань сервера: ліміт і профіль ТВ use case-и беруть звідси.

    Збирається при першому зверненні, тож крок із налаштуванням має йти раніше.
    """
    # Обовʼязкові налаштування: ці сценарії за ними нікуди не ходять.
    monkeypatch.setenv(
        "SLATE_DATABASE_URL", "postgresql+psycopg://app:app@localhost:5432/app"
    )
    return build_container(Settings())


@pytest.fixture
def settings_desk(uow: UnitOfWorkFactory, clock: FakeClock) -> SettingsDesk:
    return SettingsDesk(uow=uow, clock=clock)


@given(parsers.parse("в кабінеті ліміт скачувань {gb:d} ГБ"))
@when(parsers.parse("в кабінеті ліміт скачувань змінено на {gb:d} ГБ"))
def cabinet_limit(portal: BlockingPortal, settings_desk: SettingsDesk, gb: int) -> None:
    portal.call(settings_desk.change, {"download_limit_gb": gb})


@given("в кабінеті Dolby Vision телевізора вимкнено")
@when("в кабінеті Dolby Vision телевізора вимкнено")
def cabinet_dv_off(portal: BlockingPortal, settings_desk: SettingsDesk) -> None:
    portal.call(settings_desk.change, {"tv_dolby_vision": False})


@given(parsers.parse("в кабінеті найбільший бітрейт телевізора {mbps:d} Мбіт/с"))
@when(
    parsers.parse("в кабінеті найбільший бітрейт телевізора змінено на {mbps:d} Мбіт/с")
)
def cabinet_mbps(
    portal: BlockingPortal, settings_desk: SettingsDesk, mbps: int
) -> None:
    portal.call(settings_desk.change, {"tv_max_mbps": mbps})


@given(parsers.re(r"в кабінеті мови пошуку (?P<codes>.+)$"))
@when(parsers.re(r"в кабінеті мови пошуку змінено на (?P<codes>.+)$"))
def cabinet_languages(
    portal: BlockingPortal, settings_desk: SettingsDesk, codes: str
) -> None:
    portal.call(settings_desk.change, {"languages": _quoted(codes)})


@given(parsers.parse('в кабінеті найнижча якість "{quality}"'))
@when(parsers.parse('в кабінеті найнижча якість змінено на "{quality}"'))
def cabinet_min_quality(
    portal: BlockingPortal, settings_desk: SettingsDesk, quality: str
) -> None:
    portal.call(settings_desk.change, {"min_quality": quality})


@given("в кабінеті екранки ввімкнено")
@when("в кабінеті екранки ввімкнено")
def cabinet_screeners_on(portal: BlockingPortal, settings_desk: SettingsDesk) -> None:
    portal.call(settings_desk.change, {"screeners": True})


@when("в кабінеті екранки вимкнено")
def cabinet_screeners_off(portal: BlockingPortal, settings_desk: SettingsDesk) -> None:
    portal.call(settings_desk.change, {"screeners": False})


@then("жодну роздачу не перевірено")
def nothing_checked(streamer: FakeStreamer) -> None:
    assert streamer.added == []


@pytest.fixture
def check_file(
    server: Container,
    streamer: FakeStreamer,
    probe: FakeProbe,
    owned: OwnedLookup,
    clock: FakeClock,
    settings_desk: SettingsDesk,
) -> CheckFile:
    return replace(
        server.search_check.check_file,
        **search_profile(settings_desk),
        streamer=streamer,
        probe=probe,
        owned=owned,
        clock=clock,
        # Контейнер `server` дивиться на вигадану базу: памʼять прочитаного ці сценарії не перевіряють.
        read_files=None,
    )


class SearchJobs:
    """Задачі перевірки роздач і надсилання результату: бере з черги й виконує, як воркер."""

    def __init__(
        self,
        portal: BlockingPortal,
        engine: AsyncEngine,
        clock: FakeClock,
        check: SearchCheck,
        deliver: DeliverSearch,
    ) -> None:
        self.portal = portal
        self.check = check
        self.deliver = deliver
        self.checks = PostgresJobQueue(engine, clock, only=(SEARCH_CHECK_JOB,))
        self.deliveries = PostgresJobQueue(engine, clock, only=(SEARCH_DELIVER_JOB,))
        self.search: Job | None = None  # остання виконана задача пошуку

    async def claim_check(self) -> Job:
        job = await self.checks.claim("test")
        assert job is not None, "задачі перевірки роздачі нема в черзі"
        return job

    async def run_check(self, job: Job) -> None:
        await self.check.execute(job.payload)
        await self.checks.complete(job.id, attempt=job.attempts)

    async def check_all(self) -> None:
        while (job := await self.checks.claim("test")) is not None:
            await self.run_check(job)

    async def deliver_all(self) -> None:
        while (job := await self.deliveries.claim("test")) is not None:
            await self.deliver.execute(job.payload)
            await self.deliveries.complete(job.id, attempt=job.attempts)

    def finish(self) -> None:
        """Усі перевірки, що чекають, і надсилання результату."""
        self.portal.call(self.check_all)
        self.portal.call(self.deliver_all)


@pytest.fixture
def jobs(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    check_file: CheckFile,
    clock: FakeClock,
    queue: PostgresJobQueue,
    downloads: FakeDownloads,
    settings_desk: SettingsDesk,
    server: Container,
) -> SearchJobs:
    check = replace(
        server.search_check,
        uow=uow,
        messenger=messenger,
        check_file=check_file,
        clock=clock,
        queue=queue,
    )
    deliver = DeliverSearch(
        uow=uow,
        messenger=messenger,
        space=SpaceLeft(
            viewing=uow, downloads=downloads, **limit_profile(settings_desk)
        ),
    )
    return SearchJobs(portal, engine, clock, check, deliver)


@pytest.fixture(autouse=True)
def _capture_logs(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)


@pytest.fixture
def chat(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    catalog: FakeCatalog,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
) -> HandleChatMessage:
    return HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger, queue=queue, ids=ids, clock=clock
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
    catalog: FakeCatalog,
    clock: FakeClock,
    queue: PostgresJobQueue,
    owned: OwnedLookup,
    streamer: FakeStreamer,
    ids: SequentialIds,
    downloads: FakeDownloads,
    one_version: OneVersion,
) -> HandleChatClick:
    return HandleChatClick(
        search_clicks=SearchClicks(
            uow=uow,
            messenger=messenger,
            clock=clock,
            queue=queue,
            owned=owned,
            streamer=streamer,
            ids=ids,
            waiting=add_to_waitlist(uow, messenger, clock, ids, catalog),
            replacing=one_version,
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


@pytest.fixture
def run_search(
    server: Container,
    settings_desk: SettingsDesk,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    index: FakeIndex,
    catalog: FakeCatalog,
    clock: FakeClock,
    queue: PostgresJobQueue,
    owned: OwnedLookup,
) -> RunSearch:
    return replace(
        server.run_search,
        uow=uow,
        index=EnabledTrackers(index=index, settings=SettingsDesk(uow=uow, clock=clock)),
        **search_profile(settings_desk),
        catalog=catalog,
        messenger=messenger,
        clock=clock,
        queue=queue,
        owned=owned,
        trackers=None,
    )


def _result_text(messenger: FakeMessenger) -> str:
    texts = [change.text for _, change in messenger.edits if change.text]
    assert texts, "результату нема"
    return texts[-1]


ACK_TITLE = "🔎 Пошук"


def _result_message(messenger: FakeMessenger) -> tuple[str, OutgoingMessage]:
    """Останнє повідомлення з результатом пошуку (не підтвердження) та його id."""
    found = [
        (f"m{number}", message)
        for number, message in enumerate(messenger.sent, 1)
        if message.title.startswith("🔎 ") and message.title != ACK_TITLE
    ]
    assert found, "повідомлення з результатом нема"
    return found[-1]


def _result_now(messenger: FakeMessenger) -> str:
    """Текст повідомлення з результатом з урахуванням його правок."""
    message_id, message = _result_message(messenger)
    texts = [c.text for sent, c in messenger.edits if sent.id == message_id and c.text]
    return texts[-1] if texts else message.text


def _buttons(messenger: FakeMessenger) -> list[Button]:
    message_id, message = _result_message(messenger)
    keyboards = [message.buttons] + [
        c.buttons
        for sent, c in messenger.edits
        if sent.id == message_id and c.buttons is not None
    ]
    assert keyboards[-1], "кнопок нема"
    return [button for row in keyboards[-1] for button in row]


def _quoted(values: str) -> list[str]:
    return [value.strip().strip('"') for value in values.split(",")]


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
        'TMDB знає "{title}" мовою "{language}" як "{other}" з постером "{poster}"'
    )
)
def tmdb_knows(
    catalog: FakeCatalog, title: str, language: str, other: str, poster: str
) -> None:
    catalog.matches[title, language] = TitleMatch(
        tmdb_id=1, kind="movie", title=other, poster=poster, imdb_id="tt1"
    )


@pytest.fixture
def jellyfin() -> FakeJellyfinSearch:
    return FakeJellyfinSearch()


@given(
    parsers.re(
        r'Jellyfin знає (?P<kind>фільм|серіал) (?P<tmdb_id>\d+) з назвами "(?P<ua>[^"]+)" і "(?P<en>[^"]+)", '
        r'рік (?P<year>\d+), постер "(?P<poster>[^"]+)"'
    )
)
def jellyfin_knows(
    jellyfin: FakeJellyfinSearch,
    kind: str,
    tmdb_id: str,
    ua: str,
    en: str,
    year: str,
    poster: str,
) -> None:
    jellyfin.works.append(
        Work(
            kind="movie" if kind == "фільм" else "tv",
            tmdb_id=int(tmdb_id),
            names={"uk": ua, "en": en},
            year=int(year),
            poster=poster,
        )
    )


@given(
    parsers.parse(
        'у Jellyfin твір {tmdb_id:d} російською "{ru}", а мовою оригіналу "{original}"'
    )
)
def jellyfin_other_names(
    jellyfin: FakeJellyfinSearch, tmdb_id: int, ru: str, original: str
) -> None:
    # Мови "xx" нема в TMDB — тоді Jellyfin віддає оригінальну назву.
    _jellyfin_work(jellyfin, tmdb_id).names.update(ru=ru, xx=original)


@given("Jellyfin не відповідає на пошук назв")
def jellyfin_search_down(jellyfin: FakeJellyfinSearch) -> None:
    jellyfin.down = True


@pytest.fixture
def wikidata() -> FakeWikidata:
    return FakeWikidata()


@given(
    parsers.parse('Jellyfin дає фільму {tmdb_id:d} IMDb-id "{imdb}"'),
)
def jellyfin_imdb(jellyfin: FakeJellyfinSearch, tmdb_id: int, imdb: str) -> None:
    next(w for w in jellyfin.works if w.tmdb_id == tmdb_id).imdb = imdb


@given(parsers.parse('Wikidata знає, що фільм "{imdb}" триває {minutes:d} хвилин'))
@when(parsers.parse('Wikidata знає, що фільм "{imdb}" триває {minutes:d} хвилин'))
def wikidata_knows(wikidata: FakeWikidata, imdb: str, minutes: int) -> None:
    wikidata.minutes[imdb] = minutes


@given(parsers.parse('Wikidata знає, що фільм "{imdb}" знято мовою "{language}"'))
def wikidata_original_language(
    wikidata: FakeWikidata, imdb: str, language: str
) -> None:
    wikidata.languages.setdefault(imdb, []).append(language)


@then(parsers.parse('Wikidata спитано про мову фільму "{imdb}"'))
def wikidata_asked_language(wikidata: FakeWikidata, imdb: str) -> None:
    assert wikidata.language_asked == [imdb]


@then("Wikidata про мову не питали")
def wikidata_not_asked_language(wikidata: FakeWikidata) -> None:
    assert wikidata.language_asked == []


@then("каталог спитано про мову оригіналу")
def catalog_asked_original(catalog: FakeCatalog) -> None:
    assert catalog.original_asked == 1


@given(parsers.parse('каталог знає, що фільм знято мовою "{language}"'))
def catalog_original_language(catalog: FakeCatalog, language: str) -> None:
    catalog.original = language


@given("Wikidata не відповідає")
def wikidata_silent(wikidata: FakeWikidata) -> None:
    wikidata.silent = True


@then(parsers.parse('Wikidata спитано про "{imdb}"'))
def wikidata_asked(wikidata: FakeWikidata, imdb: str) -> None:
    assert wikidata.asked == [imdb]


@then(parsers.parse("Wikidata спитано з очікуванням не довше {seconds:d} секунд"))
def wikidata_waited(wikidata: FakeWikidata, seconds: int) -> None:
    assert wikidata.timeouts == [seconds]


@then(parsers.parse('запит до Wikidata називає себе "{name}"'))
def wikidata_user_agent(wikidata: FakeWikidata, name: str) -> None:
    assert len(wikidata.user_agents) == 1
    assert wikidata.user_agents[0].startswith(f"{name}/")


@pytest.fixture
def tvmaze() -> FakeTvmaze:
    return FakeTvmaze()


def _jellyfin_catalog(
    monkeypatch: pytest.MonkeyPatch,
    catalog: FakeCatalog,
    jellyfin: FakeJellyfinSearch,
    wikidata: FakeWikidata,
    tvmaze: FakeTvmaze,
    *,
    key: str,
    engine: AsyncEngine | None = None,
) -> None:
    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Any:
        if request.full_url.startswith(WIKIDATA_URL):
            fake: Any = wikidata
        elif request.full_url.startswith(TVMAZE_URL):
            fake = tvmaze
        else:
            fake = jellyfin
        return fake.urlopen(request, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    runtimes: MovieRuntimes = WikidataRuntimes(base_url=WIKIDATA_URL, timeout=3)
    if engine is not None:
        runtimes = StoredMovieRuntimes(runtimes, engine)
    catalog.real = JellyfinCatalog(
        base_url=BASE_URL,
        api_key=key,
        timeout=1,
        wikidata=runtimes,
        tvmaze=TvmazeShows(base_url=TVMAZE_URL, timeout=1),
    )


@given("каталог назв — Jellyfin")
def catalog_is_jellyfin(
    monkeypatch: pytest.MonkeyPatch,
    catalog: FakeCatalog,
    jellyfin: FakeJellyfinSearch,
    wikidata: FakeWikidata,
    tvmaze: FakeTvmaze,
) -> None:
    _jellyfin_catalog(monkeypatch, catalog, jellyfin, wikidata, tvmaze, key=API_KEY)


@pytest.fixture
def restart_services(
    monkeypatch: pytest.MonkeyPatch,
    catalog: FakeCatalog,
    jellyfin: FakeJellyfinSearch,
    wikidata: FakeWikidata,
    tvmaze: FakeTvmaze,
    engine: AsyncEngine,
) -> Callable[[], None]:
    """Нові екземпляри каталогу на тій самій базі: стан у пам'яті процесу втрачено."""
    return lambda: _jellyfin_catalog(
        monkeypatch, catalog, jellyfin, wikidata, tvmaze, key=API_KEY, engine=engine
    )


@given("каталог назв — Jellyfin, знайдені тривалості фільмів зберігаються")
def catalog_is_jellyfin_remembering(restart_services: Callable[[], None]) -> None:
    restart_services()


@when("служби перезапускають")
def services_restart(restart_services: Callable[[], None]) -> None:
    restart_services()


@given("Wikidata знову відповідає")
@when("Wikidata знову відповідає")
def wikidata_answers_again(wikidata: FakeWikidata) -> None:
    wikidata.silent = False


@given("каталог назв — Jellyfin і TVmaze")
def catalog_is_jellyfin_and_tvmaze(
    monkeypatch: pytest.MonkeyPatch,
    catalog: FakeCatalog,
    jellyfin: FakeJellyfinSearch,
    wikidata: FakeWikidata,
    tvmaze: FakeTvmaze,
) -> None:
    _jellyfin_catalog(monkeypatch, catalog, jellyfin, wikidata, tvmaze, key=API_KEY)


@given("каталог назв — Jellyfin без ключа")
def catalog_is_jellyfin_keyless(
    monkeypatch: pytest.MonkeyPatch,
    catalog: FakeCatalog,
    jellyfin: FakeJellyfinSearch,
    wikidata: FakeWikidata,
    tvmaze: FakeTvmaze,
) -> None:
    _jellyfin_catalog(monkeypatch, catalog, jellyfin, wikidata, tvmaze, key="")


@given(parsers.parse('у Jellyfin серіал {tmdb_id:d} має лише TVDB-id "{tvdb}"'))
def jellyfin_only_tvdb(jellyfin: FakeJellyfinSearch, tmdb_id: int, tvdb: str) -> None:
    _jellyfin_work(jellyfin, tmdb_id).ids = {"Tvdb": tvdb}


@given(parsers.parse("у Jellyfin фільм {tmdb_id:d} без IMDb-id"))
def jellyfin_movie_no_imdb(jellyfin: FakeJellyfinSearch, tmdb_id: int) -> None:
    _jellyfin_work(jellyfin, tmdb_id).ids = {}


@given(parsers.parse("у Jellyfin серіал {tmdb_id:d} без id IMDb і TVDB"))
def jellyfin_no_ids(jellyfin: FakeJellyfinSearch, tmdb_id: int) -> None:
    _jellyfin_work(jellyfin, tmdb_id).ids = {}


def _jellyfin_work(jellyfin: FakeJellyfinSearch, tmdb_id: int) -> Work:
    return next(w for w in jellyfin.works if w.tmdb_id == tmdb_id)


@given(parsers.parse('TVmaze знає серіал {show_id:d} з IMDb "{imdb}"'))
def tvmaze_knows_imdb(tvmaze: FakeTvmaze, show_id: int, imdb: str) -> None:
    tvmaze.shows.append(Show(id=show_id, imdb=imdb))


@given(parsers.parse('TVmaze знає серіал {show_id:d} з TVDB "{tvdb}"'))
def tvmaze_knows_tvdb(tvmaze: FakeTvmaze, show_id: int, tvdb: str) -> None:
    tvmaze.shows.append(Show(id=show_id, tvdb=int(tvdb)))


def _show(tvmaze: FakeTvmaze, show_id: int) -> Show:
    return next(s for s in tvmaze.shows if s.id == show_id)


@given(
    parsers.parse("у TVmaze серіал {show_id:d} має сезон {season:d} на {count:d} серій")
)
def tvmaze_season(tvmaze: FakeTvmaze, show_id: int, season: int, count: int) -> None:
    _show(tvmaze, show_id).seasons[season] = count


@given(
    parsers.parse(
        "у TVmaze серіал {show_id:d} має анонсований сезон {season:d} без кількості серій"
    )
)
def tvmaze_announced(tvmaze: FakeTvmaze, show_id: int, season: int) -> None:
    _show(tvmaze, show_id).seasons[season] = None


@given(
    parsers.parse(
        "у TVmaze серіал {show_id:d} середня тривалість серії {minutes:d} хвилина"
    )
)
def tvmaze_runtime(tvmaze: FakeTvmaze, show_id: int, minutes: int) -> None:
    _show(tvmaze, show_id).average_runtime = minutes


@given(
    parsers.parse(
        'у TVmaze серіал {show_id:d} має назву "{name}" з країною "{country}"'
    )
)
def tvmaze_aka(tvmaze: FakeTvmaze, show_id: int, name: str, country: str) -> None:
    _show(tvmaze, show_id).akas.append((name, country))


@given("TVmaze не відповідає")
def tvmaze_down(tvmaze: FakeTvmaze) -> None:
    tvmaze.down = True


@then(parsers.parse('у TVmaze питали "{request}"'))
def tvmaze_was_asked(tvmaze: FakeTvmaze, request: str) -> None:
    assert request in tvmaze.asked


@then(parsers.parse('у TVmaze не питали "{request}"'))
def tvmaze_was_not_asked(tvmaze: FakeTvmaze, request: str) -> None:
    assert not [asked for asked in tvmaze.asked if request in asked]


@then("TVmaze нічого не питали")
def tvmaze_not_asked(tvmaze: FakeTvmaze) -> None:
    assert tvmaze.asked == []


@then(parsers.re(r"Jellyfin спитано: (?P<queries>.+)$"))
def jellyfin_asked(jellyfin: FakeJellyfinSearch, queries: str) -> None:
    assert jellyfin.asked == _quoted(queries)


@then(parsers.parse("у збереженому пошуку id TMDB {tmdb_id:d}"))
def stored_tmdb_id(portal: BlockingPortal, engine: AsyncEngine, tmdb_id: int) -> None:
    async def read() -> list[int]:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT data FROM searches"))
            return [data["match"]["tmdb_id"] for (data,) in rows]

    assert portal.call(read) == [tmdb_id]


@given(parsers.parse("тривалість твору за TMDB {minutes:d} хвилин"))
def runtime(catalog: FakeCatalog, minutes: int) -> None:
    catalog.runtime = minutes


@given("TMDB недоступний")
def tmdb_down(catalog: FakeCatalog) -> None:
    catalog.down = True


@given("Prowlarr недоступний")
def prowlarr_down(index: FakeIndex) -> None:
    index.down = True


@when("Prowlarr знову відповідає")
def prowlarr_up(index: FakeIndex) -> None:
    index.down = False


@given(parsers.parse('Prowlarr не відповідає на запит "{query}"'))
def prowlarr_fails(index: FakeIndex, query: str) -> None:
    index.failing.add(query)


@given(parsers.parse('Prowlarr за запитом "{query}" віддає роздачі:'))
def prowlarr_releases(index: FakeIndex, query: str, datatable: list[list[str]]) -> None:
    _prowlarr_releases(index, query, datatable, category=None)


@given(parsers.parse('Prowlarr за запитом "{query}" віддає серіальні роздачі:'))
def prowlarr_series_releases(
    index: FakeIndex, query: str, datatable: list[list[str]]
) -> None:
    _prowlarr_releases(index, query, datatable, category=5000)


def _prowlarr_releases(
    index: FakeIndex, query: str, datatable: list[list[str]], *, category: int | None
) -> None:
    header, *rows = datatable
    index.releases[query] = [
        FoundRelease(
            category=category,
            title=row["назва"],
            indexer=row["трекер"],
            link=row["лінк"],
            info_hash="" if row["трекер"] == "RuTracker" else info_hash_of(row["лінк"]),
            seeders=int(row["сіди"]),
            size=int(float(row.get("ГБ", "10")) * GB),
        )
        for row in (dict(zip(header, values, strict=True)) for values in rows)
    ]


@given(parsers.parse('Prowlarr за запитом "{query}" віддає {count:d} роздач'))
def prowlarr_many(index: FakeIndex, query: str, count: int) -> None:
    index.releases[query] = [
        FoundRelease(
            title=f"Дюна 2021 2160p WEB-DL HDR10+ Ukr v{n}",
            indexer="Toloka",
            link=f"l{n}",
            seeders=1000 - n,
            size=20 * GB,
        )
        for n in range(count)
    ]


@given(
    parsers.parse(
        'Prowlarr за запитом "{query}" віддає {count:d} роздач з довгими назвами'
    )
)
def prowlarr_long_names(index: FakeIndex, query: str, count: int) -> None:
    index.releases[query] = [
        FoundRelease(
            title=f"Дуже довга назва {'роздачі ' * 20}1080p v{n}",
            indexer="Toloka",
            link=f"long{n}",
            size=10 * GB,
            seeders=100 - n,
        )
        for n in range(count)
    ]


@when(parsers.parse('людина "{chat_user_id}" пише в чат "{message}"'))
def writes(
    portal: BlockingPortal, chat: HandleChatMessage, chat_user_id: str, message: str
) -> None:
    portal.call(chat.execute, ChatPerson(chat_user_id), message)


@given(parsers.parse('людина шукає "{message}"'))
@when(parsers.parse('людина шукає "{message}"'))
def searches(
    portal: BlockingPortal,
    chat: HandleChatMessage,
    run_search: RunSearch,
    queue: PostgresJobQueue,
    jobs: SearchJobs,
    message: str,
) -> None:
    portal.call(chat.execute, ChatPerson("1002"), f"/find {message}")
    # Раніший пошук міг лишити в черзі задачу ходу пошуку, яка вже настала.
    job = portal.call(_claim, queue, SEARCH_JOB)
    portal.call(run_search.execute, job.payload)
    jobs.finish()


@when(parsers.parse('людина шукає "{message}" ще раз'))
def searches_again(
    portal: BlockingPortal,
    chat: HandleChatMessage,
    run_search: RunSearch,
    new_queue: Callable[[], PostgresJobQueue],
    jobs: SearchJobs,
    message: str,
) -> None:
    """У черзі лишилися задачі першого пошуку (перевірка роздач): береться саме задача пошуку."""
    portal.call(chat.execute, ChatPerson("1002"), f"/find {message}")
    job = portal.call(new_queue().claim, "test")
    while job is not None and job.kind != SEARCH_JOB:
        job = portal.call(new_queue().claim, "test")
    assert job is not None, "задачі пошуку нема в черзі"
    portal.call(run_search.execute, job.payload)
    jobs.finish()


@given(parsers.parse('людина натискає кнопку "{label}"'))
@when(parsers.parse('людина натискає кнопку "{label}"'))
def clicks_button(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    button = next((b for b in _buttons(messenger) if b.text == label), None)
    assert button is not None, (
        f"кнопки {label!r} нема, є {[b.text for b in _buttons(messenger)]}"
    )
    data = {"action": button.action.value, **button.args}
    portal.call(clicks.execute, ChatPerson("1002"), data)


@then(parsers.re(r"Prowlarr спитано про (?P<queries>.+)$"))
def asked(index: FakeIndex, queries: str) -> None:
    assert index.queries == _quoted(queries)


@then(parsers.re(r"у збереженому пошуку роздачі: (?P<links>.+)$"))
def stored(portal: BlockingPortal, engine: AsyncEngine, links: str) -> None:
    async def read() -> list[str]:
        async with engine.connect() as conn:
            rows = await conn.execute(text("SELECT data FROM searches"))
            return [row["link"] for (data,) in rows for row in data["rows"]]

    assert portal.call(read) == _quoted(links)


@then(parsers.parse('надісланий результат досі містить "{fragment}"'))
def sent_result_has(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _result_now(messenger)


def _card_now(messenger: FakeMessenger) -> tuple[CardBlock, ...]:
    """Картка повідомлення з результатом з урахуванням правок."""
    message_id, message = _result_message(messenger)
    cards = [message.card] + [
        c.card for sent, c in messenger.edits if sent.id == message_id and c.card
    ]
    assert cards[-1] is not None, "результат не картка"
    return cards[-1]


@then(parsers.parse('результат — картка з постером "{poster}" і заголовком "{title}"'))
def result_is_card(messenger: FakeMessenger, poster: str, title: str) -> None:
    _, message = _result_message(messenger)
    assert message.card is not None, "результат не картка"
    assert (message.title, message.image) == (title, poster)


@then(parsers.re(r"заголовки картки результату: (?P<names>.+)$"))
def card_headings(messenger: FakeMessenger, names: str) -> None:
    headings = [b.text for b in _card_now(messenger) if b.kind is BlockKind.HEADING]
    assert headings == _quoted(names)


@then(parsers.re(r"кнопки картки результату: (?P<labels>.+)$"))
def card_buttons(messenger: FakeMessenger, labels: str) -> None:
    texts = [b.text for block in _card_now(messenger) for b in block.buttons]
    assert texts == _quoted(labels)


@then(parsers.parse('результат містить "{fragment}"'))
def result_has(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _result_now(messenger)


@then(parsers.parse("результат такий:"))
def result_is(messenger: FakeMessenger, docstring: str) -> None:
    assert _result_now(messenger) == docstring


@then(parsers.re(r"групи результату: (?P<names>.+)$"))
def result_groups(messenger: FakeMessenger, names: str) -> None:
    lines = _result_now(messenger).split("\n\n")[0:]
    groups = [
        block.split("\n")[0]
        for block in lines
        if block[:1].isalpha() and not block.startswith(("трейлери", "Нічого"))
    ]
    assert groups == _quoted(names)


@then(parsers.parse('результат не містить "{fragment}"'))
def result_has_not(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in _result_now(messenger)


@then(parsers.re(r"кнопки результату: (?P<labels>.+)$"))
def result_buttons(messenger: FakeMessenger, labels: str) -> None:
    assert [b.text for b in _buttons(messenger)] == _quoted(labels)


@then(
    parsers.parse(
        'надіслано повідомлення "{title}" з текстом "{body}" і картинкою "{image}"'
    )
)
def sent_with_image(
    messenger: FakeMessenger, title: str, body: str, image: str
) -> None:
    assert [(m.title, m.text, m.image) for m in messenger.sent] == [
        (title, body, image)
    ]


@then(parsers.parse("в черзі {count:d} задача пошуку"))
def queued(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    async def read() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = 'search'")
            return int((await conn.execute(query)).scalar_one())

    assert portal.call(read) == count


@then(
    parsers.parse(
        'надіслано одне повідомлення з заголовком "{title}" і текстом "{body}"'
    )
)
def only_sent(messenger: FakeMessenger, title: str, body: str) -> None:
    assert [(m.title, m.text) for m in messenger.sent] == [(title, body)]
    assert messenger.edits == []


@then("TMDB ще не питали")
def tmdb_not_asked(catalog: FakeCatalog) -> None:
    assert catalog.finds == []


@then(
    parsers.parse(
        'результат прийшов новим повідомленням "{title}" з картинкою "{image}"'
    )
)
def result_is_new(messenger: FakeMessenger, title: str, image: str) -> None:
    assert len(messenger.sent) == 2
    message = messenger.sent[1]
    assert (message.title, message.image) == (title, image)
    assert messenger.edits == []


@then(parsers.parse('результат прийшов новим повідомленням "{title}" без картинки'))
def result_is_new_without_image(messenger: FakeMessenger, title: str) -> None:
    assert len(messenger.sent) == 2
    message = messenger.sent[1]
    assert (message.title, message.image) == (title, None)


@then("підтвердження не правили")
def ack_untouched(messenger: FakeMessenger) -> None:
    assert [m.title for m in messenger.sent].count(ACK_TITLE) == 1
    assert "m1" not in [sent.id for sent, _ in messenger.edits]


@then("правили лише повідомлення з результатом")
def only_result_edited(messenger: FakeMessenger) -> None:
    # Повідомлення «пошук завершено» — окрема відповідь, а не другий результат.
    assert len([m for m in messenger.sent if not m.title.startswith("✅ ")]) == 2
    assert {sent.id for sent, _ in messenger.edits} == {"m2"}


@then(parsers.parse("повідомлень у чаті {count:d}"))
def sent_count(messenger: FakeMessenger, count: int) -> None:
    assert len(messenger.sent) == count
    assert messenger.edits == []


@given("пошук падає з несподіваною помилкою")
def search_crashes(index: FakeIndex) -> None:
    index.crash = True


@when("воркер черги виконує задачу пошуку")
def worker_runs_search(
    portal: BlockingPortal,
    run_search: RunSearch,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> None:
    processor = JobProcessor(
        queue=queue,
        handlers={SEARCH_JOB: run_search.execute},
        retry=RetryPolicy(
            max_attempts=3,
            base_delay=timedelta(seconds=1),
            max_delay=timedelta(seconds=1),
        ),
        clock=clock,
        worker_id="test",
    )
    assert portal.call(processor.run_next)


@then(parsers.parse('задача пошуку провалена без повтору з помилкою "{fragment}"'))
def search_failed_for_good(
    portal: BlockingPortal, engine: AsyncEngine, fragment: str
) -> None:
    ((state, attempts, error),) = _rows(
        portal,
        engine,
        "SELECT state, attempts, last_error FROM jobs WHERE kind = 'search'",
    )
    assert (state, attempts) == ("failed", 1)
    assert fragment in str(error)


@when("воркер виконує ту саму задачу пошуку двічі")
def runs_search_twice(
    portal: BlockingPortal,
    run_search: RunSearch,
    queue: PostgresJobQueue,
    jobs: SearchJobs,
) -> None:
    job = portal.call(_claim, queue, SEARCH_JOB)
    portal.call(run_search.execute, job.payload)
    portal.call(run_search.execute, job.payload)
    jobs.finish()


@when("канал не приймає результат, а повтор задачі вдається")
def runs_search_after_outage(
    portal: BlockingPortal,
    run_search: RunSearch,
    queue: PostgresJobQueue,
    messenger: FakeMessenger,
    jobs: SearchJobs,
) -> None:
    job = portal.call(_claim, queue, SEARCH_JOB)
    portal.call(run_search.execute, job.payload)
    portal.call(jobs.check_all)
    delivery = portal.call(_claim, jobs.deliveries, SEARCH_DELIVER_JOB)
    messenger.unavailable = True
    with pytest.raises(MessengerUnavailable):
        portal.call(jobs.deliver.execute, delivery.payload)
    messenger.unavailable = False
    portal.call(jobs.deliver.execute, delivery.payload)


@then(parsers.parse("результат разом із заголовком не довший за {limit:d} символів"))
def fits_caption(messenger: FakeMessenger, limit: int) -> None:
    title = _result_message(messenger)[1].title
    assert len(title) + len(_result_now(messenger)) <= limit


@then(parsers.parse('надіслано повідомлення з заголовком "{title}"'))
def sent_title(messenger: FakeMessenger, title: str) -> None:
    assert messenger.sent[-1].title == title


@then(parsers.parse('жодне повідомлення чи лог не містить "{fragment}"'))
def never_leaks(
    messenger: FakeMessenger, caplog: pytest.LogCaptureFixture, fragment: str
) -> None:
    assert len(messenger.sent) > 1, "кнопка нічого не відповіла"
    shown = [f"{m.title} {m.text} {m.image}" for m in messenger.sent]
    shown += [f"{c.title} {c.text}" for _, c in messenger.edits]
    assert not [s for s in shown if fragment in s]
    own = [r for r in caplog.records if not r.name.startswith("pytest_bdd")]
    assert not [r for r in own if fragment in r.getMessage()]


async def _claim(queue: PostgresJobQueue, kind: str) -> Job:
    """Наступна задача потрібного виду; задачі інших видів лишаються виконаними."""
    while (job := await queue.claim("test")) is not None:
        await queue.complete(job.id, attempt=job.attempts)
        if job.kind == kind:
            return job
    raise AssertionError(f"задачі {kind} нема в черзі")


@given("виклики перевірок пошуку забуто")
@when("виклики перевірок пошуку забуто")
def forget_search_checks(streamer: FakeStreamer, probe: FakeProbe) -> None:
    """Далі сценарій дивиться лише на те, що зробили дії після пошуку."""
    for calls in (streamer.added, streamer.removed, streamer.preloaded):
        calls.clear()
    streamer.speed_waits.clear()
    probe.calls.clear()


def _last_keyboard(messenger: FakeMessenger) -> list[Button]:
    return [button for row in messenger.sent[-1].buttons for button in row]


def _first_pick(messenger: FakeMessenger, action: Action) -> Button:
    """Перший номер видачі, але з потрібною дією: стрім чи скачування цієї роздачі."""
    pick = _buttons(messenger)[0]
    return Button(pick.text, action, pick.args)


def _click(portal: BlockingPortal, clicks: HandleChatClick, button: Button) -> None:
    data = {"action": button.action.value, **button.args}
    portal.call(clicks.execute, ChatPerson("1002"), data)


@given(parsers.parse('людина натискає під повідомленням "{label}"'))
@when(parsers.parse('людина натискає під повідомленням "{label}"'))
def clicks_under_message(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    found = [b for b in _last_keyboard(messenger) if b.text == label]
    assert found, f"кнопки «{label}» під повідомленням нема"
    _click(portal, clicks, found[0])


@given(parsers.parse("людина натискає номер {number:d} відсіяної роздачі"))
@when(parsers.parse("людина натискає номер {number:d} відсіяної роздачі"))
def clicks_hidden_number(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    number: int,
) -> None:
    """Номера в видачі нема, але кнопка зі старого повідомлення ще працює: вона несе місце роздачі."""
    wait = next(b for b in _last_keyboard(messenger) if b.action is Action.WAIT)
    _click(
        portal,
        clicks,
        Button(str(number), Action.PICK, {"search": wait.args["search"], "n": number}),
    )


@when(parsers.parse('людина натискає стару кнопку "{label}"'))
def clicks_old_page_button(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    """«Інші варіанти» лишилися в старих повідомленнях: кнопка несе сторінку 2."""
    assert label == "Інші варіанти"
    wait = next(b for b in _last_keyboard(messenger) if b.action is Action.WAIT)
    _click(
        portal,
        clicks,
        Button(label, Action.PAGE, {"search": wait.args["search"], "page": 2}),
    )


@pytest.fixture
def remembered() -> list[Button]:
    """Кнопки, що людина бачила в старому вигляді повідомлення."""
    return []


@when(parsers.parse('людина запам\'ятовує кнопку "{label}"'))
def remembers_button(
    messenger: FakeMessenger, remembered: list[Button], label: str
) -> None:
    remembered.append(next(b for b in _buttons(messenger) if b.text == label))


@when("людина натискає запам'ятовану кнопку")
def clicks_remembered(
    portal: BlockingPortal, clicks: HandleChatClick, remembered: list[Button]
) -> None:
    _click(portal, clicks, remembered[-1])


@then(parsers.parse('стрім поставлено для роздачі "{link}"'))
def stream_for_release(portal: BlockingPortal, engine: AsyncEngine, link: str) -> None:
    async def read() -> list[str]:
        async with engine.connect() as conn:
            jobs = await conn.execute(
                text("SELECT payload FROM jobs WHERE kind = 'stream'")
            )
            found = []
            for (payload,) in jobs:
                data = await conn.execute(
                    text("SELECT data FROM searches WHERE id = :id"),
                    {"id": UUID(payload["search_id"])},
                )
                rows = data.scalar_one()["rows"]
                found.append(rows[int(payload["number"]) - 1]["link"])
            return found

    assert portal.call(read) == [link]


@then(parsers.parse('відповідь на натискання має заголовок "{title}"'))
def reply_title(messenger: FakeMessenger, title: str) -> None:
    assert messenger.sent[-1].title == title


@when(parsers.parse('людина двічі натискає кнопку "{label}"'))
def double_clicks_button(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    button = next((b for b in _buttons(messenger) if b.text == label), None)
    assert button is not None, f"кнопки {label!r} нема"
    _click(portal, clicks, button)
    _click(portal, clicks, button)


_CARD_ACTIONS = {
    "🔎 Перевірити": "check",
    "▶️ Стрім": "stream",
    "⬇️ Скачати": "download",
}


@when(parsers.parse('людина натискає стару кнопку картки "{label}"'))
def clicks_old_card_button(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    label: str,
) -> None:
    """Картки у чаті лишилися з минулого релізу: кнопка несе `search` і `n`, як колись."""
    pick = _buttons(messenger)[0]
    data = {"action": _CARD_ACTIONS[label], **pick.args}
    portal.call(clicks.execute, ChatPerson("1002"), data)


@when("воркер виконує скачування")
def runs_download(run_download: Callable[[], None]) -> None:
    run_download()


_ADVICE_MARKS = {"🟢 стрім": "▶️ стрім", "🔵 скачати": "⬇️ скачати"}


@then(parsers.parse('результат радить "{advice}"'))
def result_advises(messenger: FakeMessenger, advice: str) -> None:
    """Порада роздачі у видачі — ▶️ чи ⬇️ у рядку номера."""
    mark = next(m for a, m in _ADVICE_MARKS.items() if advice.startswith(a))
    assert mark in _result_now(messenger)


@then(parsers.parse('останнє повідомлення містить "{fragment}"'))
def last_has(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in messenger.sent[-1].text


@then(parsers.re(r"кнопки повідомлення: (?P<labels>.+)$"))
def message_buttons(messenger: FakeMessenger, labels: str) -> None:
    assert [b.text for b in _last_keyboard(messenger)] == _quoted(labels)


@then(parsers.parse('висновок містить "{fragment}"'))
def verdict_has(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _result_text(messenger)


@then(parsers.parse('висновок не містить "{fragment}"'))
def verdict_has_not(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in _result_text(messenger)


@then(parsers.parse('в черзі {count:d} задача "{kind}"'))
def queued_kind(
    portal: BlockingPortal, engine: AsyncEngine, count: int, kind: str
) -> None:
    async def read() -> int:
        async with engine.connect() as conn:
            query = text("SELECT count(*) FROM jobs WHERE kind = :kind")
            return int((await conn.execute(query, {"kind": kind})).scalar_one())

    assert portal.call(read) == count


@given(parsers.re(r"у файлі (?P<feature>moov у кінці|погане переплетення|відео AV1)"))
def file_feature(probe: FakeProbe, feature: str) -> None:
    if feature == "moov у кінці":
        probe.moov_at_end = True
    elif feature == "погане переплетення":
        probe.interleave_gap = 200 * 1024**2
    else:
        probe.video_codec = "av1"


@given(parsers.parse("у файлі Dolby Vision профілю {profile:d}"))
def file_dv(probe: FakeProbe, profile: int) -> None:
    probe.dv_profile = profile


@given("у файлі доріжки без роздільності, кадрів, каналів і бітрейту")
def file_bare(probe: FakeProbe) -> None:
    probe.bare = True


@given("ffprobe не читає файл")
def probe_fails(probe: FakeProbe) -> None:
    probe.failing = True


@given("TorrServer недоступний")
def torrserver_down(streamer: FakeStreamer) -> None:
    streamer.down = True


@given("qBittorrent недоступний")
def qbit_down(downloads: FakeDownloads) -> None:
    downloads.down = True


@given("TorrServer не віддає список файлів")
def no_files(streamer: FakeStreamer) -> None:
    streamer.no_files = True


@given("у TorrServer на роздачі нема ні пірів, ні списку файлів")
def no_peers_no_files(streamer: FakeStreamer) -> None:
    streamer.no_files = True
    streamer.peer_count = 0


@then(parsers.re(r"список файлів чекали: (?P<waits>[\d, ]+) секунд"))
def files_waited(streamer: FakeStreamer, waits: str) -> None:
    assert streamer.file_waits == [float(x) for x in waits.split(",")]


@then("ffprobe нічого не читав")
def probe_untouched(probe: FakeProbe) -> None:
    assert probe.calls == []


@then(parsers.parse('роздачу "{link}" перевіряли'))
def was_checked(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) in streamer.added


@then(parsers.parse('роздачу "{link}" не перевіряли'))
def was_not_checked(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) not in streamer.added


@when("виконано одну перевірку")
def runs_one_check(portal: BlockingPortal, jobs: SearchJobs) -> None:
    portal.call(jobs.run_check, portal.call(jobs.claim_check))


def _stored_rows(portal: BlockingPortal, engine: AsyncEngine) -> list[list[Any]]:
    """Рядки кожного збереженого пошуку."""
    stored = _rows(portal, engine, "SELECT data FROM searches")
    return [cast(dict[str, Any], data)["rows"] for (data,) in stored]


@then("в одному пошуку всі роздачі мають висновок, а в другому — жодна")
def one_search_finished(portal: BlockingPortal, engine: AsyncEngine) -> None:
    done = sorted(
        sum(bool(row["check"]) for row in rows) for rows in _stored_rows(portal, engine)
    )
    assert done == [0, 3]


@then("в кожному пошуку одна придатна роздача")
def one_usable_each(portal: BlockingPortal, engine: AsyncEngine) -> None:
    unknown = replies.short_verdict(Verdict.UNKNOWN)
    usable = [
        sum(row["check"] not in ("", unknown) for row in rows)
        for rows in _stored_rows(portal, engine)
    ]
    assert usable == [1, 1]


@given(parsers.parse('роздача "{link}" вже є в TorrServer'))
@given(parsers.parse('у TorrServer роздача "{link}" додана'))
@when(parsers.parse('роздачу "{link}" додали в TorrServer після пошуку'))
def in_torrserver(streamer: FakeStreamer, link: str) -> None:
    streamer.torrents[info_hash_of(link)] = "Дюна"


@given(parsers.parse('роздача "{link}" лишилась у TorrServer від перерваної перевірки'))
def leftover(streamer: FakeStreamer, link: str) -> None:
    streamer.torrents[info_hash_of(link)] = CHECK_TITLE


@given(parsers.parse('у qBittorrent роздача "{link}" скачана на {percent:d}%'))
def in_qbittorrent(downloads: FakeDownloads, link: str, percent: int) -> None:
    downloads.put(info_hash_of(link), progress=percent / 100)


@then("TorrServer нічого не додавали")
def nothing_added(streamer: FakeStreamer) -> None:
    assert streamer.added == []


@then("TorrServer нічого не прибирали")
def nothing_removed(streamer: FakeStreamer) -> None:
    assert streamer.removed == []


@then(parsers.parse('торент роздачі "{link}" додано й прибрано'))
def added_and_removed(streamer: FakeStreamer, link: str) -> None:
    info_hash = info_hash_of(link)
    assert info_hash in streamer.added
    assert info_hash in streamer.removed
    assert info_hash not in streamer.torrents


@then(parsers.parse('торент роздачі "{link}" прибрано'))
def removed(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) in streamer.removed


@then(parsers.parse("ffprobe читав найбільший файл не довше {limit:d} секунд"))
def probed_biggest(probe: FakeProbe, limit: int) -> None:
    assert len(probe.calls) == 1
    url, timeout = probe.calls[0]
    assert "index=2&" in url
    assert 0 < timeout <= limit


# --- Порада з файлу ---


@given(
    parsers.parse(
        "у файлі найбільше відео {gigabytes} ГБ тривалістю {minutes:d} хвилин"
    )
)
def file_size_and_duration(
    streamer: FakeStreamer, probe: FakeProbe, gigabytes: str, minutes: int
) -> None:
    size = int(float(gigabytes.replace(",", ".")) * GB)
    streamer.file_list = [TorrentFile(2, size, "Film/film.mkv")]
    probe.duration = minutes * 60.0


@given(
    parsers.parse(
        "у файлі сезон з {count:d} серій по {gigabytes:d} ГБ, "
        "серія триває {minutes:d} хвилин"
    )
)
def file_season(
    streamer: FakeStreamer,
    probe: FakeProbe,
    count: int,
    gigabytes: int,
    minutes: int,
) -> None:
    streamer.file_list = [
        TorrentFile(n, gigabytes * GB, f"Show/S01E{n:02}.mkv")
        for n in range(1, count + 1)
    ]
    probe.duration = minutes * 60.0


@given(parsers.parse('у файлі мова аудіодоріжки "{language}"'))
def file_language(probe: FakeProbe, language: str) -> None:
    probe.audio_language = language


@given(parsers.parse('у файлі роздачі "{link}" мови аудіодоріжок: {languages}'))
def release_languages(probe: FakeProbe, link: str, languages: str) -> None:
    probe.audio_languages[info_hash_of(link)] = tuple(_quoted(languages))


@given("у файлі аудіодоріжка без мови й без назви")
def file_track_without_language_and_title(probe: FakeProbe) -> None:
    probe.audio_language = None
    probe.audio_title = None


@given("у файлі аудіодоріжка без мови")
def file_without_language(probe: FakeProbe) -> None:
    probe.audio_language = None


@then(parsers.re(r"рядок роздачі (?P<number>\d+) (?P<mark>з|без) 🇺🇦"))
def row_ua(messenger: FakeMessenger, number: str, mark: str) -> None:
    lines = _result_now(messenger).splitlines()
    line = next(x for x in lines if x.startswith(f"{number}. "))
    assert ("🇺🇦" in line) == (mark == "з"), line


@then(parsers.parse('збережена тривалість фільму "{imdb}" — {minutes:d} хвилин'))
def stored_runtime(
    portal: BlockingPortal, engine: AsyncEngine, imdb: str, minutes: int
) -> None:
    async def read() -> list[int]:
        async with engine.connect() as conn:
            query = text("SELECT minutes FROM movie_runtimes WHERE imdb_id = :imdb")
            return list((await conn.execute(query, {"imdb": imdb})).scalars())

    assert portal.call(read) == [minutes]


@given("у файлі нема тривалості")
def file_without_duration(probe: FakeProbe) -> None:
    probe.duration = 0.0


@given(parsers.parse("TorrServer заміряє {mbps:d} Мбіт/с"))
@when(parsers.parse("TorrServer заміряє {mbps:d} Мбіт/с"))
def measured_speed(streamer: FakeStreamer, mbps: int) -> None:
    streamer.speeds = [float(mbps)]


@given(parsers.parse("TorrServer віддає список файлів за {seconds:d} секунд"))
def slow_files(streamer: FakeStreamer, seconds: int) -> None:
    streamer.files_delay = float(seconds)


@then(
    parsers.parse("замір і ffprobe разом зі списком файлів не довше {limit:d} секунд")
)
def check_fits(streamer: FakeStreamer, probe: FakeProbe, limit: int) -> None:
    left = limit - streamer.files_delay
    assert len(streamer.speed_waits) == 1
    assert 0 < streamer.speed_waits[0] <= left
    assert len(probe.calls) == 1
    assert 0 < probe.calls[0][1] <= left


# --- «▶️ Стрім» ---

STREAM_BASE = "http://tv.lan:8090"


@dataclass
class StreamSetup:
    root: Path
    base: str = STREAM_BASE
    library: bool = True


@pytest.fixture
def stream_setup(tmp_path: Path) -> StreamSetup:
    root = tmp_path / "strm"
    root.mkdir()
    return StreamSetup(root)


@pytest.fixture
def works(
    uow: UnitOfWorkFactory, ids: SequentialIds, queue: PostgresJobQueue
) -> LinkWork:
    return LinkWork(uow=uow, ids=ids, queue=queue)


@pytest.fixture
def media_server() -> FakeMediaServer:
    return FakeMediaServer()


def _stream_release(
    setup: StreamSetup,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    media_server: FakeMediaServer,
    works: LinkWork,
    one_version: OneVersion | None = None,
) -> StreamRelease:
    return StreamRelease(
        searches=uow,
        viewing=uow,
        messenger=messenger,
        queue=queue,
        clock=clock,
        catalog=catalog,
        streamer=streamer,
        library=FilesystemStrmLibrary(str(setup.root)) if setup.library else None,
        stream_base=setup.base,
        media_server=media_server,
        series=RegisterSeries(
            uow=uow, catalog=catalog, clock=clock, settings=FixedSettings()
        ),
        works=works,
        one_version=one_version,
    )


@pytest.fixture
def last_payloads() -> dict[str, Any]:
    """Остання виконана задача кожного виду: щоб виконати її ще раз, як після збою."""
    return {}


@pytest.fixture
def run_stream(
    stream_setup: StreamSetup,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    media_server: FakeMediaServer,
    works: LinkWork,
    portal: BlockingPortal,
    last_payloads: dict[str, Any],
    one_version: OneVersion,
) -> Callable[..., None]:
    """Виконує наступну задачу стріму; налаштування читаються в мить виконання."""

    def run(*, again: bool = False) -> None:
        if not again:
            last_payloads[STREAM_JOB] = portal.call(_claim, queue, STREAM_JOB).payload
        use_case = _stream_release(
            stream_setup,
            uow,
            messenger,
            queue,
            clock,
            catalog,
            streamer,
            media_server,
            works,
            one_version,
        )
        portal.call(use_case.execute, last_payloads[STREAM_JOB])

    return run


@given(
    parsers.parse(
        'назви твору за TMDB: українською "{ua}", англійською "{en}", рік {year:d}'
    )
)
def work_names(catalog: FakeCatalog, ua: str, en: str, year: int) -> None:
    catalog.work = WorkDetails(ua=ua, en=en, year=year)


@given(parsers.parse('TMDB знає, що "{title}" — серіал'))
def tmdb_series(catalog: FakeCatalog, title: str) -> None:
    for key, found in list(catalog.matches.items()):
        if key[0] == title:
            catalog.matches[key] = replace(found, kind="tv")


@given("TorrServer віддає файли:")
def torrent_files(streamer: FakeStreamer, datatable: list[list[str]]) -> None:
    streamer.file_list = [
        TorrentFile(int(number), int(size) * 1024**2, path)
        for number, size, path in datatable[1:]
    ]


@given(parsers.parse('файл фільму в роздачі "{link}" названо "{name}"'))
def film_file(streamer: FakeStreamer, link: str, name: str) -> None:
    streamer.files_by_hash[info_hash_of(link)] = [
        TorrentFile(1, 5_000, "Film/info.nfo"),
        TorrentFile(2, 20 * 1024**3, f"Film/{name}"),
        TorrentFile(3, 100, "Film/subs.srt"),
    ]


@given("тека .strm зникла")
def library_gone(stream_setup: StreamSetup) -> None:
    stream_setup.root.rmdir()


@given("Jellyfin недоступний")
def jellyfin_down(media_server: FakeMediaServer) -> None:
    media_server.down = True


@given("не задано адресу потоку")
def no_stream_base(stream_setup: StreamSetup) -> None:
    stream_setup.base = ""


@given("не задано теку .strm")
def no_library(stream_setup: StreamSetup) -> None:
    stream_setup.library = False


@given(parsers.parse("швидкість рою за замірами: {speeds}"))
def swarm_speeds(streamer: FakeStreamer, speeds: str) -> None:
    streamer.speeds = [float(value) for value in speeds.split(",")]


@when("воркер виконує стрім")
def run_queued_stream(run_stream: Callable[[], None]) -> None:
    run_stream()


@given("людина ставить роздачу на стрім")
@when("людина ставить роздачу на стрім")
def streams_release(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    run_stream: Callable[[], None],
) -> None:
    _click(portal, clicks, _first_pick(messenger, Action.STREAM))
    run_stream()


@when(parsers.parse("людина ставить відсіяну роздачу {number:d} на стрім"))
def streams_hidden_release(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    run_stream: Callable[[], None],
    number: int,
) -> None:
    wait = next(b for b in _buttons(messenger) if b.action is Action.WAIT)
    args = {"search": wait.args["search"], "n": number}
    _click(portal, clicks, Button(str(number), Action.STREAM, args))
    run_stream()


@when(parsers.parse('людина ставить роздачу на стрім з каналу "{channel}"'))
def streams_release_from(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    run_stream: Callable[[], None],
    channel: str,
) -> None:
    from_channel = replace(clicks, channel=Channel(channel))
    _click(portal, from_channel, _first_pick(messenger, Action.STREAM))
    run_stream()


@when(parsers.parse('людина ставить роздачу на скачування з каналу "{channel}"'))
def downloads_release_from(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    run_download: Callable[[], None],
    channel: str,
) -> None:
    from_channel = replace(clicks, channel=Channel(channel))
    _click(portal, from_channel, _first_pick(messenger, Action.DOWNLOAD))
    run_download()


@then(parsers.parse('в журналі єдиний запис додано з каналу "{channel}"'))
def history_channel(portal: BlockingPortal, engine: AsyncEngine, channel: str) -> None:
    rows = _rows(portal, engine, "SELECT to_jsonb(views) ->> 'channel' FROM views")
    assert [tuple(row) for row in rows] == [(channel,)]


def _rewrite(
    portal: BlockingPortal, engine: AsyncEngine, query: str, value: str
) -> None:
    async def run() -> None:
        async with engine.begin() as conn:
            result = await conn.execute(text(query), {"value": value})
            assert result.rowcount == 1

    portal.call(run)


@given(parsers.parse('збережений пошук зроблено ще з каналу "{channel}"'))
def search_from_channel(
    portal: BlockingPortal, engine: AsyncEngine, channel: str
) -> None:
    _rewrite(
        portal,
        engine,
        "UPDATE searches SET data ="
        " jsonb_set(data, '{channel}', to_jsonb(CAST(:value AS text)))",
        channel,
    )


@given(parsers.parse('задачу стріму в черзі поставлено ще з каналу "{channel}"'))
def stream_job_from_channel(
    portal: BlockingPortal, engine: AsyncEngine, channel: str
) -> None:
    _rewrite(
        portal,
        engine,
        "UPDATE jobs SET payload ="
        " jsonb_set(payload, '{channel}', to_jsonb(CAST(:value AS text)))"
        " WHERE kind = 'stream' AND state = 'queued'",
        channel,
    )


@then("в журналі єдиний запис без каналу")
def history_without_channel(portal: BlockingPortal, engine: AsyncEngine) -> None:
    rows = _rows(portal, engine, "SELECT to_jsonb(views) ->> 'channel' FROM views")
    assert [tuple(row) for row in rows] == [(None,)]


@given("людина запускає стрім роздачі")
@when("людина запускає стрім роздачі")
def starts_stream(
    portal: BlockingPortal, clicks: HandleChatClick, messenger: FakeMessenger
) -> None:
    """Лише натискання: задача стоїть у черзі, воркер її ще не взяв."""
    _click(portal, clicks, _first_pick(messenger, Action.STREAM))


@pytest.fixture
def measured_for() -> list[timedelta]:
    return []


@when("воркер заміряє швидкість до кінця")
def measure_until_done(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    streamer: FakeStreamer,
    measured_for: list[timedelta],
) -> None:
    measure = MeasureSpeed(uow=uow, queue=queue, clock=clock, streamer=streamer)
    started = clock.now()
    for _ in range(100):
        job = portal.call(queue.claim, "test")
        if job is None:
            break

        async def done(claimed: Job = job) -> None:
            await queue.complete(claimed.id, attempt=claimed.attempts)

        portal.call(done)
        if job.kind == MEASURE_JOB:
            portal.call(measure.execute, job.payload)
    measured_for.append(clock.now() - started)


@then(parsers.parse("замір тривав {seconds:d} секунд"))
def measure_lasted(measured_for: list[timedelta], seconds: int) -> None:
    assert measured_for == [timedelta(seconds=seconds)]


@then(
    parsers.parse('торент роздачі "{link}" збережено в TorrServer з назвою "{title}"')
)
def kept_with_title(streamer: FakeStreamer, link: str, title: str) -> None:
    info_hash = info_hash_of(link)
    assert info_hash in streamer.kept
    assert streamer.titles_added.get(info_hash) == title


@then(
    parsers.parse('торент роздачі "{link}" лишається в TorrServer під назвою "{title}"')
)
def stays_with_title(streamer: FakeStreamer, link: str, title: str) -> None:
    assert streamer.torrents.get(info_hash_of(link)) == title


@then(parsers.parse('TorrServer прогріває файл {number:d} роздачі "{link}"'))
def preloads(streamer: FakeStreamer, number: int, link: str) -> None:
    assert streamer.preloaded == [(info_hash_of(link), number)]


def _strm_files(root: Path) -> list[str]:
    return sorted(
        str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()
    )


@then("у теці .strm нема файлів")
def no_strm(stream_setup: StreamSetup) -> None:
    assert _strm_files(stream_setup.root) == []


@then(parsers.re(r"у теці \.strm лише файли: (?P<files>.+)$"))
def strm_files(stream_setup: StreamSetup, files: str) -> None:
    assert _strm_files(stream_setup.root) == _quoted(files)


@then(
    parsers.parse(
        'файл "{path}" веде на файл {number:d} роздачі "{link}" за адресою "{base}"'
    )
)
def strm_content(
    stream_setup: StreamSetup, path: str, number: int, link: str, base: str
) -> None:
    content = (stream_setup.root / path).read_bytes().decode()
    assert content == f"{base}/stream?link={info_hash_of(link)}&index={number}&play"


@then(parsers.parse("Jellyfin перечитав бібліотеки {count:d} раз"))
def refreshed(media_server: FakeMediaServer, count: int) -> None:
    assert media_server.refreshes == count


def _rows(
    portal: BlockingPortal, engine: AsyncEngine, sql: str
) -> list[tuple[object, ...]]:
    async def read() -> list[tuple[object, ...]]:
        async with engine.connect() as conn:
            return [tuple(row) for row in await conn.execute(text(sql))]

    return portal.call(read)


@then(
    parsers.parse(
        'в історії запис: людина "{person}", "{title}", якість "{quality}", трекер "{tracker}", зараз'
    )
)
def history_row(
    portal: BlockingPortal,
    engine: AsyncEngine,
    clock: FakeClock,
    person: str,
    title: str,
    quality: str,
    tracker: str,
) -> None:
    rows = _rows(
        portal,
        engine,
        "SELECT u.chat_user_id, v.title, v.quality, v.tracker, v.watched_at "
        "FROM views v JOIN telegram_users u ON u.user_id = v.user_id",
    )
    assert rows == [(person, title, quality, tracker, clock.now())]


@then("у списку стеження за серіалами порожньо")
def no_watches(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _rows(portal, engine, "SELECT 1 FROM series_watches") == []


@then("історія порожня")
def no_history(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger
) -> None:
    assert "❌" in _result_text(messenger)
    assert _rows(portal, engine, "SELECT 1 FROM views") == []


@then(parsers.parse("в журналі замірів: {journal}"))
def journal_rows(portal: BlockingPortal, engine: AsyncEngine, journal: str) -> None:
    rows = _rows(
        portal, engine, "SELECT tracker, seeders, leechers, mbps FROM speed_samples"
    )
    shown = [
        f"{tracker}, сіди {seeders}, лічери {leechers}, {cast(float, mbps):g} Мбіт/с"
        for tracker, seeders, leechers, mbps in rows
    ]
    assert shown == ([] if journal == "порожньо" else [journal])


# --- «⬇️ Скачати» ---


@pytest.fixture
def run_download(
    server: Container,
    settings_desk: SettingsDesk,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    works: LinkWork,
    portal: BlockingPortal,
    last_payloads: dict[str, Any],
) -> Callable[..., None]:
    def run(*, again: bool = False) -> None:
        if not again:
            last_payloads[DOWNLOAD_JOB] = portal.call(
                _claim, queue, DOWNLOAD_JOB
            ).payload
        use_case = replace(
            server.download_release,
            searches=uow,
            viewing=uow,
            messenger=messenger,
            queue=queue,
            clock=clock,
            catalog=catalog,
            streamer=streamer,
            downloads=downloads,
            **limit_profile(settings_desk),
            fulfilled=None,
            works=works,
        )
        portal.call(use_case.execute, last_payloads[DOWNLOAD_JOB])

    return run


@when("людина ставить роздачу на скачування")
@given("людина ставить роздачу на скачування")
def downloads_release(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    run_download: Callable[[], None],
) -> None:
    _click(portal, clicks, _first_pick(messenger, Action.DOWNLOAD))
    run_download()


@given("людина запускає скачування роздачі")
def starts_download(
    portal: BlockingPortal, clicks: HandleChatClick, messenger: FakeMessenger
) -> None:
    _click(portal, clicks, _first_pick(messenger, Action.DOWNLOAD))


@given(
    parsers.parse(
        'у qBittorrent є торент "{name}" категорії "{category}" на {size:d} ГБ, скачано {percent:d}%'
    )
)
def other_torrent(
    downloads: FakeDownloads, name: str, category: str, size: int, percent: int
) -> None:
    downloads.put(
        info_hash_of(name),
        name=name,
        category=category,
        size=size * GB,
        progress=percent / 100,
    )


@given(parsers.parse('роздача "{link}" є в qBittorrent у категорії "{category}"'))
def present_in(downloads: FakeDownloads, link: str, category: str) -> None:
    downloads.put(info_hash_of(link), category=category, progress=0.5)


@given(parsers.parse("на диску скачувань вільно {size:d} ГБ"))
def free_space(downloads: FakeDownloads, size: int) -> None:
    downloads.free = size * GB


@then(
    parsers.parse(
        'qBittorrent отримав роздачу "{link}" як "{name}" у категорії "{category}"'
    )
)
def qbit_added(downloads: FakeDownloads, link: str, name: str, category: str) -> None:
    assert downloads.added == [(info_hash_of(link), name, category)]


@then(parsers.parse('qBittorrent поклав "{link}" у теку скачувань "{folder}"'))
def qbit_folder(downloads: FakeDownloads, link: str, folder: str) -> None:
    assert downloads.folders == {info_hash_of(link): folder}


@then(parsers.parse('у qBittorrent лишився торент "{name}"'))
def torrent_stays(downloads: FakeDownloads, name: str) -> None:
    assert info_hash_of(name) in downloads.items


@then("qBittorrent нічого не додавали")
def qbit_nothing(downloads: FakeDownloads) -> None:
    assert downloads.added == []
    assert downloads.removed == []


@then(parsers.parse('відповідь на скачування містить "{fragment}"'))
def download_reply(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment in _result_text(messenger)


@then("помилку додавання показано в дзвіночку")
def add_failed_notice(messenger: FakeMessenger) -> None:
    assert [change.notice for _, change in messenger.edits if change.text] == [
        NoticeKind.ADD_FAILED
    ]


@then(parsers.parse("у скачуваннях додано {count:d} роздач"))
def added_count(downloads: FakeDownloads, count: int) -> None:
    assert len(downloads.added) == count


@then(parsers.re(r"позначки «скачано» в історії: (?P<marks>.+)$"))
def download_marks(portal: BlockingPortal, engine: AsyncEngine, marks: str) -> None:
    rows = _rows(portal, engine, "SELECT downloaded FROM views ORDER BY downloaded")
    expected = [] if marks == "порожньо" else [m == "так" for m in _quoted(marks)]
    assert [downloaded for (downloaded,) in rows] == expected


@then(
    parsers.parse(
        'в історії скачування: людина "{person}", "{title}", якість "{quality}", трекер "{tracker}"'
    )
)
def download_history(
    portal: BlockingPortal,
    engine: AsyncEngine,
    person: str,
    title: str,
    quality: str,
    tracker: str,
) -> None:
    rows = _rows(
        portal,
        engine,
        "SELECT u.chat_user_id, v.title, v.quality, v.tracker "
        "FROM views v JOIN telegram_users u ON u.user_id = v.user_id WHERE v.downloaded",
    )
    assert rows == [(person, title, quality, tracker)]


# --- неповні серіали ---


def topic_url(link: str) -> str:
    return f"https://prowlarr.test/1/download?link={link}"


@given(parsers.parse('у роздачі "{link}" є лінк на .torrent топіка'))
def has_torrent_link(index: FakeIndex, streamer: FakeStreamer, link: str) -> None:
    for query, releases in index.releases.items():
        index.releases[query] = [
            replace(r, torrent_url=topic_url(link)) if r.link == link else r
            for r in releases
        ]
    streamer.topics[topic_url(link)] = info_hash_of(link)


@given(parsers.parse("за TMDB у сезоні {count:d} серій"))
def season_has(catalog: FakeCatalog, count: int) -> None:
    catalog.episodes = count


@given(
    parsers.parse('у роздачі серії "{show}" сезону {season:d} з {first:d} по {last:d}')
)
def release_episodes_of(
    streamer: FakeStreamer, show: str, season: int, first: int, last: int
) -> None:
    streamer.file_list = [
        TorrentFile(n, 900 * 1024**2, f"{show}/{show}.S{season:02d}E{n:02d}.mkv")
        for n in range(first, last + 1)
    ]


@given(parsers.parse("у роздачі серії з {first:d} по {last:d}"))
def release_episodes(streamer: FakeStreamer, first: int, last: int) -> None:
    streamer.file_list = [
        TorrentFile(n, 900 * 1024**2, f"Dune/Dune.S01E{n:02d}.mkv")
        for n in range(first, last + 1)
    ]


@given(parsers.parse('у роздачі "{link}" серії сезону {season:d}'))
def season_files(streamer: FakeStreamer, link: str, season: int) -> None:
    streamer.files_by_hash[info_hash_of(link)] = [
        TorrentFile(n, 900 * 1024**2, f"Dune/Dune.S{season:02d}E{n:02d}.mkv")
        for n in (1, 2)
    ]


@when("людина відкриває /series")
def opens_series(portal: BlockingPortal, chat: HandleChatMessage) -> None:
    portal.call(chat.execute, ChatPerson("1002"), "/series")


@then(parsers.parse('у списку серіалів {count:d} раз "{fragment}"'))
def series_rows(messenger: FakeMessenger, count: int, fragment: str) -> None:
    assert messenger.sent[-1].text.count(fragment) == count


# --- автор пошуку ---


@when("воркер виконує пошук")
def runs_search(
    portal: BlockingPortal,
    run_search: RunSearch,
    queue: PostgresJobQueue,
    jobs: SearchJobs,
) -> None:
    job = portal.call(_claim, queue, SEARCH_JOB)
    portal.call(run_search.execute, job.payload)
    jobs.finish()


@then(parsers.re(r"автори збережених пошуків: (?P<people>.+)$"))
def search_authors(
    portal: BlockingPortal, uow: UnitOfWorkFactory, engine: AsyncEngine, people: str
) -> None:
    chats = {
        str(user_id): str(chat)
        for chat, user_id in _rows(
            portal, engine, "SELECT chat_user_id, user_id FROM telegram_users"
        )
    }
    ids = _rows(portal, engine, "SELECT id FROM searches")

    async def read() -> list[str]:
        async with uow() as tx:
            records = [await tx.searches.get(cast(UUID, i)) for (i,) in ids]
        return [chats.get(str(r.user_id), "ніхто") for r in records if r is not None]

    assert sorted(portal.call(read)) == sorted(_quoted(people))


@then(parsers.parse('задача "{kind}" несе автора "{person}"'))
def job_author(
    portal: BlockingPortal, engine: AsyncEngine, kind: str, person: str
) -> None:
    async def read() -> list[str | None]:
        async with engine.connect() as conn:
            found = await conn.execute(
                text(
                    "SELECT u.chat_user_id FROM jobs j LEFT JOIN telegram_users u "
                    "ON u.user_id::text = j.payload ->> 'user_id' WHERE j.kind = :kind"
                ),
                {"kind": kind},
            )
            return [chat for (chat,) in found]

    assert portal.call(read) == [person]


# --- тег автора ---


@when("скачування докачалось і воркер перевіряє готовність")
def download_finishes(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
) -> None:
    ((info_hash, name, category),) = downloads.added
    downloads.put(info_hash, name=name, category=category, progress=1.0)
    clock.advance(CHECK_EVERY)
    watch = WatchDownload(
        downloads=downloads,
        messenger=messenger,
        queue=queue,
        clock=clock,
        media_server=FakeMediaServer(),
        viewing=uow,
    )
    job = portal.call(_claim, queue, READY_JOB)
    portal.call(watch.execute, job.payload)


def _tagged(
    portal: BlockingPortal, engine: AsyncEngine, messages: list[OutgoingMessage]
) -> list[str]:
    """Кого тегає кожне повідомлення: id у чаті або «ніхто»."""
    chats = {
        str(user_id): str(chat)
        for chat, user_id in _rows(
            portal, engine, "SELECT chat_user_id, user_id FROM telegram_users"
        )
    }
    return [chats.get(str(m.mention), "ніхто") for m in messages]


def _is_result(message: OutgoingMessage) -> bool:
    return message.title.startswith("🔎 ") and message.title != ACK_TITLE


@then(parsers.re(r"результати пошуку тегають: (?P<people>.+)$"))
def results_tag(
    portal: BlockingPortal,
    engine: AsyncEngine,
    messenger: FakeMessenger,
    people: str,
) -> None:
    results = [m for m in messenger.sent if _is_result(m)]
    assert _tagged(portal, engine, results) == _quoted(people)


@then("решта повідомлень без тегу")
def others_untagged(messenger: FakeMessenger) -> None:
    others = [m for m in messenger.sent if not _is_result(m)]
    assert others, "інших повідомлень нема"
    assert [m.mention for m in others] == [None] * len(others)


@then(parsers.parse('повідомлення "{title}" тегає "{person}"'))
def message_tags(
    portal: BlockingPortal,
    engine: AsyncEngine,
    messenger: FakeMessenger,
    title: str,
    person: str,
) -> None:
    found = [m for m in messenger.sent if m.title == title]
    assert _tagged(portal, engine, found) == [person]


# --- Одночасні задачі (features/parallel_releases.feature) ---


class Held:
    """Перевірка, що стоїть на ffprobe: торент уже доданий, висновку ще нема."""

    def __init__(self) -> None:
        self.gate: asyncio.Event | None = None
        self.future: Future[None] | None = None


@pytest.fixture
def held(portal: BlockingPortal) -> Iterator[Held]:
    state = Held()
    yield state
    _finish(portal, state)


def _finish(portal: BlockingPortal, held: Held) -> None:
    async def release() -> None:
        if held.gate is not None:
            held.gate.set()

    portal.call(release)
    if held.future is not None:
        held.future.result(timeout=10)


@given("перевірка роздачі триває")
def check_in_progress(
    portal: BlockingPortal,
    check_file: CheckFile,
    probe: FakeProbe,
    held: Held,
) -> None:
    original = probe.probe
    stalled: list[str] = []

    async def stalls_first(url: str, within: float) -> ProbeData:
        if not stalled:
            stalled.append(url)
            assert held.gate is not None
            reached.set()
            await held.gate.wait()
        return await original(url, within)

    async def new_event() -> asyncio.Event:
        return asyncio.Event()

    reached = portal.call(new_event)
    held.gate = portal.call(new_event)
    probe.probe = stalls_first  # type: ignore[method-assign]
    held.future = portal.start_task_soon(_check_once, check_file)
    portal.call(reached.wait)


async def _check_once(check_file: CheckFile) -> None:
    await check_file.execute(_checked_row())


def _checked_row() -> SearchRow:
    return SearchRow(
        title="Дюна 2021 2160p WEB-DL DV Ukr",
        link="web",
        indexer="Toloka",
        size=20 * GB,
        seeders=100,
        res="2160p",
        source="WEB-DL",
        hdr="DV",
        ua=True,
        advice="",
    )


@given("перевірка додає ту саму роздачу за мить до стріму")
def check_sneaks_in(streamer: FakeStreamer) -> None:
    original = streamer.add
    sneaked = False

    async def add(
        source: TorrentSource, title: str, within: float, *, keep: bool = False
    ) -> None:
        nonlocal sneaked
        if not sneaked:
            sneaked = True
            await original(source, CHECK_TITLE, within)
        await original(source, title, within, keep=keep)

    streamer.add = add  # type: ignore[method-assign]


@when("перевірка роздачі закінчується")
def check_finishes(portal: BlockingPortal, held: Held) -> None:
    _finish(portal, held)


@when("друга перевірка тієї самої роздачі проходить повністю")
def second_check(portal: BlockingPortal, check_file: CheckFile) -> None:
    portal.call(_check_once, check_file)


@then(parsers.parse('торент роздачі "{link}" ще є в TorrServer'))
def still_there(streamer: FakeStreamer, link: str) -> None:
    assert info_hash_of(link) in streamer.torrents


@when("дві роздачі по 20 ГБ ставлять на скачування одночасно")
def two_downloads(
    portal: BlockingPortal,
    server: Container,
    settings_desk: SettingsDesk,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    clicks: HandleChatClick,
    queue: PostgresJobQueue,
    clock: FakeClock,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    works: LinkWork,
) -> None:
    _click(portal, clicks, _first_pick(messenger, Action.DOWNLOAD))
    job = portal.call(_claim, queue, DOWNLOAD_JOB)
    release = replace(
        server.download_release,
        searches=uow,
        viewing=uow,
        messenger=messenger,
        queue=queue,
        clock=clock,
        catalog=catalog,
        streamer=streamer,
        downloads=downloads,
        **limit_profile(settings_desk),
        remux=None,
        fulfilled=None,
        works=works,
    )
    listing = downloads.torrents

    async def slow_listing() -> list[DownloadTorrent]:
        found = await listing()
        await asyncio.sleep(0.1)  # відповідь qBittorrent іде мережею
        return found

    downloads.torrents = slow_listing  # type: ignore[method-assign]
    load = streamer.load
    links = iter(("web", "web-2"))

    async def load_other(link: str, within: float) -> TorrentSource:
        return await load(next(links), within)

    streamer.load = load_other  # type: ignore[method-assign]

    async def both() -> None:
        other = {**job.payload, "view_id": uuid4().hex}
        await asyncio.gather(release.execute(job.payload), release.execute(other))

    portal.call(both)


@then("qBittorrent отримав лише одну з них")
def only_one_added(downloads: FakeDownloads) -> None:
    assert len(downloads.added) == 1


@when("два стріми одночасно пишуть .strm у нову теку серіалу")
def two_writes(
    portal: BlockingPortal, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, held: Held
) -> None:
    root = tmp_path / "library"
    root.mkdir()
    library = FilesystemStrmLibrary(str(root))
    is_dir = Path.is_dir

    def slow_is_dir(path: Path) -> bool:
        found = is_dir(path)
        if path.name == "Show":
            time_module.sleep(0.2)  # обидва записи встигають не знайти теку
        return found

    monkeypatch.setattr(Path, "is_dir", slow_is_dir)

    async def both() -> list[object]:
        return list(
            await asyncio.gather(
                library.write([(("shows", "Show", "a.strm"), "a")]),
                library.write([(("shows", "Show", "b.strm"), "b")]),
                return_exceptions=True,
            )
        )

    portal.call(both)


@then("обидва файли .strm записано")
def both_written(tmp_path: Path) -> None:
    folder = tmp_path / "library" / "shows" / "Show"
    assert sorted(p.name for p in folder.glob("*.strm")) == ["a.strm", "b.strm"]


@then(parsers.re(r"в історії додано (?P<what>фільм|серіал)$"))
def history_kind(portal: BlockingPortal, engine: AsyncEngine, what: str) -> None:
    rows = _rows(portal, engine, "SELECT to_jsonb(v)->'series' FROM views v")
    assert [tuple(row) for row in rows] == [(what == "серіал",)]


# --- Результат після перевірок (features/search_checked, unchecked, resume) ---


@when("виконано лише задачу пошуку")
def runs_search_only(
    portal: BlockingPortal,
    run_search: RunSearch,
    engine: AsyncEngine,
    clock: FakeClock,
    jobs: SearchJobs,
) -> None:
    searches_queue = PostgresJobQueue(engine, clock, only=(SEARCH_JOB,))
    jobs.search = portal.call(_claim, searches_queue, SEARCH_JOB)
    portal.call(run_search.execute, jobs.search.payload)


@when("задачу пошуку виконують ще раз")
def reruns_search(
    portal: BlockingPortal, run_search: RunSearch, jobs: SearchJobs
) -> None:
    assert jobs.search is not None
    portal.call(run_search.execute, jobs.search.payload)


@then(parsers.parse('у чаті лише «шукаю» для "{query}"'))
def only_searching(messenger: FakeMessenger, query: str) -> None:
    assert [m.text for m in messenger.sent] == [f"Зрозумів, шукаю {query}"]
    assert messenger.edits == []


@then(parsers.parse("задач перевірки роздач у черзі: {count:d}"))
def checks_queued(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    rows = _rows(
        portal,
        engine,
        "SELECT id FROM jobs WHERE kind = 'search_check' AND state = 'queued'",
    )
    assert len(rows) == count


@when(parsers.parse("воркер перевіряє роздач: {count:d}"))
def checks_some(portal: BlockingPortal, jobs: SearchJobs, count: int) -> None:
    for _ in range(count):
        portal.call(jobs.run_check, portal.call(jobs.claim_check))


@when("воркер перевіряє всі роздачі")
def checks_all(jobs: SearchJobs) -> None:
    jobs.finish()


@when("воркер надсилає результат")
def delivers(portal: BlockingPortal, jobs: SearchJobs) -> None:
    portal.call(jobs.deliver_all)


@then("результат надіслано один раз")
def delivered_once(messenger: FakeMessenger) -> None:
    results = [
        m for m in messenger.sent if m.title.startswith("🔎 ") and m.title != ACK_TITLE
    ]
    assert len(results) == 1


@then("результат ще не надіслано")
def not_delivered(messenger: FakeMessenger) -> None:
    assert [m.title for m in messenger.sent] == [ACK_TITLE]


@then(parsers.re(r"перевірено по черзі: (?P<links>.+)$"))
def checked_in_order(streamer: FakeStreamer, links: str) -> None:
    assert streamer.added == [info_hash_of(link) for link in _quoted(links)]


@then(parsers.parse("у кожному з {count:d} пошуків перевірено роздач: {checked:d}"))
def checked_per_search(
    portal: BlockingPortal, engine: AsyncEngine, count: int, checked: int
) -> None:
    rows = _rows(portal, engine, "SELECT data FROM searches")
    found = [
        sum(bool(r["check"]) for r in cast(dict[str, Any], data)["rows"])
        for (data,) in rows
    ]
    assert found == [checked] * count


@given(parsers.parse('роздача "{link}" мертва'))
def dead_release(streamer: FakeStreamer, link: str) -> None:
    streamer.dead_links.add(link)


@given(parsers.parse('перевірка файлу роздачі "{link}" падає з несподіваною помилкою'))
def probe_crashes(probe: FakeProbe, link: str) -> None:
    original = probe.probe

    async def crashes(url: str, within: float) -> ProbeData:
        if info_hash_of(link) in url:
            raise RuntimeError("несподіваний збій перевірки")
        return await original(url, within)

    probe.probe = crashes  # type: ignore[method-assign]


@given("тривалість твору за TMDB невідома")
def runtime_unknown(catalog: FakeCatalog) -> None:
    catalog.runtime = None


@then(parsers.parse('останнє повідомлення не містить "{fragment}"'))
def last_has_not(messenger: FakeMessenger, fragment: str) -> None:
    assert fragment not in messenger.sent[-1].text


@when("першу перевірку роздачі виконують двічі")
def check_job_twice(portal: BlockingPortal, jobs: SearchJobs) -> None:
    job = portal.call(jobs.claim_check)
    portal.call(jobs.check.execute, job.payload)
    portal.call(jobs.check.execute, job.payload)


@when("дві останні перевірки закінчуються одночасно")
def checks_finish_together(
    portal: BlockingPortal, jobs: SearchJobs, probe: FakeProbe
) -> None:
    first = portal.call(jobs.claim_check)
    second = portal.call(jobs.claim_check)
    original = probe.probe

    async def both() -> None:
        together = asyncio.Barrier(2)

        async def waits(url: str, within: float) -> ProbeData:
            await together.wait()
            return await original(url, within)

        probe.probe = waits  # type: ignore[method-assign]
        async with asyncio.timeout(10):
            await asyncio.gather(jobs.run_check(first), jobs.run_check(second))

    portal.call(both)


@then(parsers.parse("задач надсилання результату поставлено: {count:d}"))
def deliveries_queued(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    rows = _rows(portal, engine, "SELECT id FROM jobs WHERE kind = 'search_deliver'")
    assert len(rows) == count


@when("задачу надсилання результату виконують двічі")
def delivery_twice(portal: BlockingPortal, jobs: SearchJobs) -> None:
    job = portal.call(_claim, jobs.deliveries, SEARCH_DELIVER_JOB)
    portal.call(jobs.deliver.execute, job.payload)
    portal.call(jobs.deliver.execute, job.payload)


def _stall_first_probe(
    portal: BlockingPortal, probe: FakeProbe, held: Held
) -> asyncio.Event:
    """Перший ffprobe стоїть, доки `held.gate` не відкриють; подія — він дійшов."""
    original = probe.probe
    stalled: list[str] = []

    async def new_event() -> asyncio.Event:
        return asyncio.Event()

    reached = portal.call(new_event)
    held.gate = portal.call(new_event)

    async def stalls_first(url: str, within: float) -> ProbeData:
        if not stalled:
            stalled.append(url)
            assert held.gate is not None
            reached.set()
            await held.gate.wait()
        return await original(url, within)

    probe.probe = stalls_first  # type: ignore[method-assign]
    return reached


@when("воркер зупиняють посеред перевірки роздачі")
def stopped_mid_check(
    portal: BlockingPortal, jobs: SearchJobs, probe: FakeProbe, held: Held
) -> None:
    job = portal.call(jobs.claim_check)
    reached = _stall_first_probe(portal, probe, held)

    async def stop() -> None:
        running = asyncio.create_task(jobs.check.execute(job.payload))
        async with asyncio.timeout(10):
            await reached.wait()
        running.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await running
        # Як воркер: перервану задачу повертає в чергу.
        await jobs.checks.requeue(job.id, attempt=job.attempts)

    portal.call(stop)


@when("перевірка першого пошуку триває, а перевірка другого проходить повністю")
def two_searches_check(
    portal: BlockingPortal, jobs: SearchJobs, probe: FakeProbe, held: Held
) -> None:
    first = portal.call(jobs.claim_check)
    second = portal.call(jobs.claim_check)
    reached = _stall_first_probe(portal, probe, held)
    held.future = portal.start_task_soon(jobs.run_check, first)
    portal.call(reached.wait)
    portal.call(jobs.run_check, second)


@when("перевірка першого пошуку закінчується")
def first_search_check_finishes(portal: BlockingPortal, held: Held) -> None:
    _finish(portal, held)


# --- Журнал зберігає повні дані роздачі (features/journal_release) ---


def _journal(portal: BlockingPortal, engine: AsyncEngine) -> dict[str, Any]:
    rows = _rows(portal, engine, "SELECT to_jsonb(v) FROM views v")
    assert len(rows) == 1, f"записів у журналі: {len(rows)}"
    entry: dict[str, Any] = rows[0][0]  # type: ignore[assignment]
    return entry


@when("задачу стріму виконано ще раз")
def reruns_stream(run_stream: Callable[..., None]) -> None:
    run_stream(again=True)


@when("задачу скачування виконано ще раз")
def reruns_download(run_download: Callable[..., None]) -> None:
    run_download(again=True)


@when(parsers.parse('торент "{link}" прибрано з qBittorrent'))
def download_removed(downloads: FakeDownloads, link: str) -> None:
    downloads.items.pop(info_hash_of(link))


@then(
    parsers.parse(
        'у журналі роздача: назва "{name}", трекер "{tracker}", хеш роздачі "{link}", '
        "розмір {size:d} ГБ, сіди {seeders:d}, лічери {leechers:d}"
    )
)
def journal_release(
    portal: BlockingPortal,
    engine: AsyncEngine,
    name: str,
    tracker: str,
    link: str,
    size: int,
    seeders: int,
    leechers: int,
) -> None:
    entry = _journal(portal, engine)
    assert {
        key: entry.get(key)
        for key in (
            "original_title",
            "tracker",
            "info_hash",
            "release_size",
            "seeders",
            "leechers",
        )
    } == {
        "original_title": name,
        "tracker": tracker,
        "info_hash": info_hash_of(link),
        "release_size": size * GB,
        "seeders": seeders,
        "leechers": leechers,
    }


@then(parsers.parse('у журналі порада "{advice}" і висновок перевірки "{check}"'))
def journal_advice(
    portal: BlockingPortal, engine: AsyncEngine, advice: str, check: str
) -> None:
    entry = _journal(portal, engine)
    assert (entry.get("advice"), entry.get("check_verdict")) == (advice, check)


@then("у журналі нема посилання з ключем трекера")
def journal_no_link(portal: BlockingPortal, engine: AsyncEngine) -> None:
    entry = _journal(portal, engine)
    assert "original_title" in entry  # запис уже має нові поля
    dumped = str(entry)
    assert "apikey" not in dumped
    assert "download?link" not in dumped


@then(parsers.parse("у журналі файл: {expected}"))
def journal_file(portal: BlockingPortal, engine: AsyncEngine, expected: str) -> None:
    entry = _journal(portal, engine)
    assert "file" in entry
    assert entry["file"] == json.loads(expected)


@then("у журналі файл невідомий")
def journal_file_unknown(portal: BlockingPortal, engine: AsyncEngine) -> None:
    entry = _journal(portal, engine)
    assert "file" in entry
    assert entry["file"] is None


@then("в журналі один запис")
def journal_single(portal: BlockingPortal, engine: AsyncEngine) -> None:
    _journal(portal, engine)


# --- Журнал зберігає швидкість і тривалість скачування (features/journal_speed) ---

MBPS = 125_000  # байт/с в одному Мбіт/с


def _journal_number(entry: dict[str, Any], key: str) -> float | None:
    assert key in entry, f"у записі журналу нема поля {key}"
    value = entry[key]
    return None if value is None else float(value)


def _expected_number(value: str) -> float | None:
    return None if value == "невідомо" else float(value.split(maxsplit=1)[0])


@when(parsers.parse('торент роздачі "{link}" прибрано з TorrServer'))
def stream_torrent_removed(streamer: FakeStreamer, link: str) -> None:
    streamer.torrents.pop(info_hash_of(link))


@when(parsers.parse("скачування йде зі швидкістю {mbps:d} Мбіт/с, готово {percent:d}%"))
def download_going(downloads: FakeDownloads, mbps: int, percent: int) -> None:
    ((info_hash, name, category),) = downloads.added
    downloads.put(
        info_hash,
        name=name,
        category=category,
        size=4_500_000_000,
        progress=percent / 100,
        speed=mbps * MBPS,
    )


@when("скачування докачалось")
def download_complete(downloads: FakeDownloads) -> None:
    ((info_hash, name, category),) = downloads.added
    downloads.put(
        info_hash, name=name, category=category, size=4_500_000_000, progress=1.0
    )


@pytest.fixture
def watcher(
    uow: UnitOfWorkFactory,
    new_queue: Callable[[], PostgresJobQueue],
    clock: FakeClock,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
) -> dict[str, Any]:
    """Воркер скачувань, що живе до перезапуску: нова черга й новий екземпляр."""
    started: dict[str, Any] = {}

    def start() -> None:
        queue = new_queue()
        started["queue"] = queue
        started["watch"] = WatchDownload(
            downloads=downloads,
            messenger=messenger,
            queue=queue,
            clock=clock,
            media_server=FakeMediaServer(),
            viewing=uow,
        )

    started["start"] = start
    start()
    return started


@when("slate перезапущено")
def slate_restarted(watcher: dict[str, Any]) -> None:
    watcher["start"]()


@when("воркер перевіряє готовність скачування")
def worker_checks_download(portal: BlockingPortal, watcher: dict[str, Any]) -> None:
    job = portal.call(_claim, watcher["queue"], READY_JOB)
    portal.call(watcher["watch"].execute, job.payload)


@then("у журналі скачування завершено")
def journal_download_complete(portal: BlockingPortal, engine: AsyncEngine) -> None:
    entry = _journal(portal, engine)
    assert "download_complete" in entry
    assert entry["download_complete"] is True


@then("у журналі скачування незавершене")
def journal_download_incomplete(portal: BlockingPortal, engine: AsyncEngine) -> None:
    entry = _journal(portal, engine)
    assert "download_complete" in entry
    assert entry["download_complete"] is False


@then("у журналі скачування невідомо")
def journal_download_unknown(portal: BlockingPortal, engine: AsyncEngine) -> None:
    entry = _journal(portal, engine)
    assert "download_complete" in entry
    assert entry["download_complete"] is None


@then(parsers.parse("у журналі скачування тривало {value}"))
def journal_download_seconds(
    portal: BlockingPortal, engine: AsyncEngine, value: str
) -> None:
    entry = _journal(portal, engine)
    assert _journal_number(entry, "download_seconds") == pytest.approx(
        _expected_number(value)
    )


@then(parsers.parse("у журналі пікова швидкість {value}"))
def journal_peak(portal: BlockingPortal, engine: AsyncEngine, value: str) -> None:
    entry = _journal(portal, engine)
    assert _journal_number(entry, "peak_mbps") == pytest.approx(_expected_number(value))


@then(parsers.parse("у журналі середня швидкість {value}"))
def journal_average(portal: BlockingPortal, engine: AsyncEngine, value: str) -> None:
    entry = _journal(portal, engine)
    assert _journal_number(entry, "average_mbps") == pytest.approx(
        _expected_number(value)
    )


# --- Журнал привʼязує додавання до твору (features/journal_works*.feature) ---


@pytest.fixture
def posters() -> FakePosters:
    return FakePosters()


@pytest.fixture
def record(uow: UnitOfWorkFactory, ids: SequentialIds) -> RecordPlayback:
    return RecordPlayback(uow=uow, ids=ids)


@given(
    parsers.parse(
        'TMDB знає "{title}" мовою "{language}" як "{other}" з id {tmdb:d} і постером "{poster}"'
    )
)
def tmdb_knows_with_id(
    catalog: FakeCatalog,
    title: str,
    language: str,
    other: str,
    tmdb: int,
    poster: str,
) -> None:
    catalog.matches[title, language] = TitleMatch(
        tmdb_id=tmdb, kind="movie", title=other, poster=poster, imdb_id=f"tt{tmdb}"
    )


@given(parsers.parse('опис твору за TMDB: "{overview}"'))
def tmdb_overview(catalog: FakeCatalog, overview: str) -> None:
    catalog.work = replace(catalog.work, overview=overview)


@given("TMDB знову працює")
def tmdb_up(catalog: FakeCatalog) -> None:
    catalog.down = False


@given("завантаження постерів не працює")
def posters_down(posters: FakePosters) -> None:
    posters.down = True


@when("завантаження постерів знову працює")
def posters_up(posters: FakePosters) -> None:
    posters.down = False


@when("минає час до повтору задачі постера")
def poster_retry_time(clock: FakeClock) -> None:
    clock.advance(timedelta(hours=1))


@when("воркер виконує задачу постера")
def runs_poster(
    portal: BlockingPortal,
    queue: PostgresJobQueue,
    uow: UnitOfWorkFactory,
    posters: FakePosters,
    clock: FakeClock,
) -> None:
    fetch = FetchPoster(uow=uow, posters=posters)
    processor = JobProcessor(
        queue=queue,
        handlers={POSTER_JOB: fetch.execute},
        retry=RetryPolicy(
            max_attempts=5,
            base_delay=timedelta(minutes=1),
            max_delay=timedelta(minutes=1),
        ),
        clock=clock,
        worker_id="test",
    )

    async def run() -> None:
        while (job := await queue.claim("test")) is not None:
            if job.kind == POSTER_JOB:
                await processor.execute(job)
                return
            await queue.complete(job.id, attempt=job.attempts)
        raise AssertionError("задачі постера нема в черзі")

    portal.call(run)


@then("задача постера чекає повтору")
def poster_waits(portal: BlockingPortal, engine: AsyncEngine) -> None:
    rows = _rows(
        portal, engine, "SELECT state, attempts FROM jobs WHERE kind = 'poster'"
    )
    assert rows == [("queued", 1)]


def _works(portal: BlockingPortal, uow: UnitOfWorkFactory) -> list[JournalWork]:
    async def read() -> list[JournalWork]:
        async with uow() as tx:
            return await tx.works.listing()

    return portal.call(read)


def _one_work(portal: BlockingPortal, uow: UnitOfWorkFactory) -> JournalWork:
    found = _works(portal, uow)
    assert len(found) == 1, f"творів у журналі: {len(found)}"
    return found[0]


@then(
    parsers.re(
        r'у журналі один твір: (?P<kind>фільм|серіал) "(?P<title>[^"]+)" / "(?P<other>[^"]+)"'
        r"(?:, рік (?P<year>\d+))?, id TMDB (?P<tmdb>\d+)$"
    )
)
def one_work(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    kind: str,
    title: str,
    other: str,
    year: str | None,
    tmdb: str,
) -> None:
    work = _one_work(portal, uow)
    assert (work.kind, work.title, work.other_title, work.tmdb_id) == (
        "movie" if kind == "фільм" else "tv",
        title,
        other,
        int(tmdb),
    )
    if year is not None:
        assert work.year == int(year)


@then(parsers.parse('у журналі один твір без id TMDB і постера: фільм "{title}"'))
def one_work_unknown(
    portal: BlockingPortal, uow: UnitOfWorkFactory, title: str
) -> None:
    work = _one_work(portal, uow)
    assert (work.kind, work.title, work.tmdb_id, work.poster_url) == (
        "movie",
        title,
        None,
        None,
    )


@then(parsers.parse('опис твору "{overview}"'))
def work_overview(
    portal: BlockingPortal, uow: UnitOfWorkFactory, overview: str
) -> None:
    assert _one_work(portal, uow).overview == overview


@then(parsers.parse('адреса постера твору "{url}"'))
def work_poster_url(portal: BlockingPortal, uow: UnitOfWorkFactory, url: str) -> None:
    assert _one_work(portal, uow).poster_url == url


@then(parsers.re(r"додавань у журналі: (?P<count>\d+), усі належать цьому твору$"))
def additions_linked(
    portal: BlockingPortal, engine: AsyncEngine, uow: UnitOfWorkFactory, count: str
) -> None:
    work = _one_work(portal, uow)
    view_ids = [row[0] for row in _rows(portal, engine, "SELECT id FROM views")]
    assert len(view_ids) == int(count)

    async def linked() -> list[UUID | None]:
        async with uow() as tx:
            return [
                None
                if (found := await tx.works.of_view(UUID(str(v)))) is None
                else found.id
                for v in view_ids
            ]

    assert portal.call(linked) == [work.id] * int(count)


def _served(
    portal: BlockingPortal, uow: UnitOfWorkFactory, *, small: bool
) -> bytes | None:
    work = _one_work(portal, uow)
    return portal.call(lambda: WorkPoster(uow=uow).execute(work.id, small=small))


@then(parsers.parse('slate віддає постер твору "{image}"'))
def serves_poster(portal: BlockingPortal, uow: UnitOfWorkFactory, image: str) -> None:
    assert _served(portal, uow, small=False) == image.encode()


@then(parsers.parse('slate віддає менший постер твору "{image}"'))
def serves_small_poster(
    portal: BlockingPortal, uow: UnitOfWorkFactory, image: str
) -> None:
    assert _served(portal, uow, small=True) == image.encode()


@then("постера твору slate не віддає")
def no_poster(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    assert _served(portal, uow, small=False) is None
    assert _served(portal, uow, small=True) is None


@given(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
@when(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
def movie_finished(
    portal: BlockingPortal, record: RecordPlayback, title: str, year: int, at: str
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Movie",
        played_to_completion=True,
        name=title,
        year=year,
        at=datetime.strptime(at, "%Y-%m-%d %H:%M").replace(tzinfo=UTC),
    )
    portal.call(record.execute, event)


@given(parsers.parse('людина залишила нотатку "{note}" до переглянутого'))
def leaves_note(portal: BlockingPortal, uow: UnitOfWorkFactory, note: str) -> None:
    async def write() -> None:
        async with uow() as tx:
            (played,) = await tx.played.recent(limit=5, offset=0)
            await played_notes().write(tx, played, note)
            await tx.commit()

    portal.call(write)


@then("запис переглянутого належить цьому твору")
def played_has_work(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    work = _one_work(portal, uow)

    async def read() -> UUID | None:
        async with uow() as tx:
            (played,) = await tx.played.recent(limit=5, offset=0)
            found = await tx.works.of_played(played.id)
            return None if found is None else found.id

    assert portal.call(read) == work.id


@then("запис переглянутого без твору")
def played_without_work(portal: BlockingPortal, uow: UnitOfWorkFactory) -> None:
    async def read() -> JournalWork | None:
        async with uow() as tx:
            (played,) = await tx.played.recent(limit=5, offset=0)
            return await tx.works.of_played(played.id)

    assert portal.call(read) is None


@then(parsers.parse('нотатка переглянутого "{note}"'))
def played_note(portal: BlockingPortal, uow: UnitOfWorkFactory, note: str) -> None:
    async def read() -> str:
        async with uow() as tx:
            (played,) = await tx.played.recent(limit=5, offset=0)
            (shown,) = await played_notes().overlay(tx, [played])
            return shown.note

    assert portal.call(read) == note


# --- Друга спроба для 4K, що не прочиталась (features/search_second_try.feature) ---


@given(parsers.parse('файл роздачі "{link}" не читається'))
def file_unreadable(probe: FakeProbe, link: str) -> None:
    probe.unreadable.add(info_hash_of(link))


@given("файли всіх роздач не читаються")
def files_unreadable(probe: FakeProbe) -> None:
    probe.failing = True


@given(parsers.parse('файл роздачі "{link}" не читається з першої спроби'))
def file_unreadable_once(probe: FakeProbe, link: str) -> None:
    original = probe.probe
    tried: list[str] = []

    async def first_fails(url: str, within: float) -> ProbeData:
        if info_hash_of(link) in url and not tried:
            tried.append(url)
            raise ProbeFailed("ffprobe не прочитав файл")
        return await original(url, within)

    probe.probe = first_fails  # type: ignore[method-assign]


@then(parsers.parse('роздачу "{link}" перевіряли разів: {count:d}'))
def checked_times(streamer: FakeStreamer, link: str, count: int) -> None:
    assert streamer.added.count(info_hash_of(link)) == count


@then(parsers.parse("роздач перевіряли двічі: {count:d}"))
def checked_twice(streamer: FakeStreamer, count: int) -> None:
    times = Counter(streamer.added)
    assert sum(n == 2 for n in times.values()) == count
    assert max(times.values()) == 2


@then(parsers.parse("роздач перевіряли один раз: {count:d}"))
def checked_once(streamer: FakeStreamer, count: int) -> None:
    assert sum(n == 1 for n in Counter(streamer.added).values()) == count


@when("воркер перевіряє всі роздачі, виконуючи кожну двічі")
def checks_all_twice(portal: BlockingPortal, jobs: SearchJobs) -> None:
    async def run() -> None:
        while (job := await jobs.checks.claim("test")) is not None:
            await jobs.check.execute(job.payload)
            await jobs.check.execute(job.payload)
            await jobs.checks.complete(job.id, attempt=job.attempts)

    portal.call(run)
    jobs.finish()


@then(parsers.parse('у лозі є "{fragment}"'))
def log_has(caplog: pytest.LogCaptureFixture, fragment: str) -> None:
    own = [
        r.getMessage() for r in caplog.records if not r.name.startswith("pytest_bdd")
    ]
    assert [m for m in own if fragment in m], own


# --- Звертання, коли пошук завершено (features/search_done_mention.feature) ---

DONE_MARK = "✅ "


def _done_messages(messenger: FakeMessenger) -> list[OutgoingMessage]:
    return [m for m in messenger.sent if m.title.startswith(DONE_MARK)]


@when(parsers.parse('пошук "{query}" запущено без автора'))
def search_without_author(
    portal: BlockingPortal, run_search: RunSearch, jobs: SearchJobs, query: str
) -> None:
    payload = {"query": query, "search_id": UUID(int=172).hex}
    portal.call(run_search.execute, payload)


@when("надсилання результату виконують ще раз")
def redeliver(portal: BlockingPortal, engine: AsyncEngine, jobs: SearchJobs) -> None:
    ((search_id,),) = _rows(portal, engine, "SELECT id FROM searches")
    portal.call(jobs.deliver.execute, {"search_id": UUID(str(search_id)).hex})


@when("надсилання результату виконує щойно запущений процес")
def redeliver_after_restart(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
) -> None:
    ((search_id,),) = _rows(portal, engine, "SELECT id FROM searches")
    fresh = DeliverSearch(uow=uow, messenger=messenger)
    portal.call(fresh.execute, {"search_id": UUID(str(search_id)).hex})


@when("всі перевірки виконано без надсилання")
def checks_without_delivery(portal: BlockingPortal, jobs: SearchJobs) -> None:
    portal.call(jobs.check_all)


@when("надсилання результату виконують одночасно двічі")
def redeliver_in_parallel(
    portal: BlockingPortal,
    engine: AsyncEngine,
    jobs: SearchJobs,
    messenger: FakeMessenger,
) -> None:
    ((search_id,),) = _rows(portal, engine, "SELECT id FROM searches")
    payload = {"search_id": UUID(str(search_id)).hex}
    send = messenger.send

    async def slow_send(message: OutgoingMessage) -> SentMessage:
        # Відправка в чат іде по мережі: інша задача встигає дійти до запису.
        await asyncio.sleep(0.3)
        return await send(message)

    messenger.send = slow_send  # type: ignore[method-assign]

    async def both() -> None:
        await asyncio.gather(
            jobs.deliver.execute(payload), jobs.deliver.execute(payload)
        )

    portal.call(both)


@then("результат без звертання")
def result_not_addressed(messenger: FakeMessenger) -> None:
    assert _result_message(messenger)[1].mention is None


@then(parsers.parse('результат звертається до "{person}"'))
def result_addressed(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger, person: str
) -> None:
    assert _tagged(portal, engine, [_result_message(messenger)[1]]) == [person]


@then(parsers.parse("повідомлень про завершення: {count:d}"))
def done_count(messenger: FakeMessenger, count: int) -> None:
    assert len(_done_messages(messenger)) == count


@then(
    parsers.parse(
        'повідомлення про завершення звертається до "{person}" і відповідає на результат'
    )
)
def done_addressed(
    portal: BlockingPortal, engine: AsyncEngine, messenger: FakeMessenger, person: str
) -> None:
    (done,) = _done_messages(messenger)
    assert _tagged(portal, engine, [done]) == [person]
    assert done.reply_to == _result_message(messenger)[0]


@then(parsers.parse('повідомлення про завершення каже "{text}"'))
def done_says(messenger: FakeMessenger, text: str) -> None:
    (done,) = _done_messages(messenger)
    assert done.text == text


# --- Хід пошуку (features/search_progress*.feature) ---


class ProgressJobs:
    """Задачі ходу пошуку: бере з черги й виконує, як воркер; `restart` — новий процес slate."""

    def __init__(
        self,
        portal: BlockingPortal,
        engine: AsyncEngine,
        clock: FakeClock,
        build: Callable[[], SearchProgress],
    ) -> None:
        self.portal = portal
        self.queue = PostgresJobQueue(engine, clock, only=(SEARCH_PROGRESS_JOB,))
        self.build = build
        self.progress = build()
        self.executed = 0

    def restart(self) -> None:
        self.progress = self.build()

    async def _run_due(self) -> None:
        while (job := await self.queue.claim("test")) is not None:
            await self.progress.execute(job.payload)
            self.executed += 1
            await self.queue.complete(job.id, attempt=job.attempts)

    def run_due(self) -> None:
        self.portal.call(self._run_due)


@pytest.fixture
def progress_jobs(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
) -> ProgressJobs:
    return ProgressJobs(
        portal,
        engine,
        clock,
        lambda: SearchProgress(uow=uow, messenger=messenger, queue=queue, clock=clock),
    )


def _ack(messenger: FakeMessenger) -> tuple[str, OutgoingMessage]:
    """Повідомлення «Зрозумів, шукаю …» та його id."""
    found = [
        (f"m{number}", message)
        for number, message in enumerate(messenger.sent, 1)
        if message.title == ACK_TITLE
    ]
    assert found, "повідомлення «шукаю» нема"
    return found[0]


def _progress(messenger: FakeMessenger) -> list[tuple[str, OutgoingMessage]]:
    """Повідомлення про хід пошуку («⏳ Дюна») та їхні id."""
    return [
        (f"m{number}", message)
        for number, message in enumerate(messenger.sent, 1)
        if message.title.startswith("⏳ ")
    ]


def _the_progress(messenger: FakeMessenger) -> tuple[str, OutgoingMessage]:
    found = _progress(messenger)
    assert len(found) == 1, f"повідомлень про хід пошуку: {len(found)}, а треба одне"
    return found[0]


def _progress_edits(messenger: FakeMessenger) -> list[str | None]:
    """Тексти правок повідомлення про хід; правка іншого повідомлення тут була б помилкою."""
    progress_id, _ = _the_progress(messenger)
    assert [sent.id for sent, _ in messenger.edits] == [progress_id] * len(
        messenger.edits
    )
    return [change.text for _, change in messenger.edits]


@when("воркер оновлює хід пошуку")
def worker_updates_progress(progress_jobs: ProgressJobs) -> None:
    progress_jobs.run_due()


@when("щойно запущений процес оновлює хід пошуку")
def restarted_updates_progress(progress_jobs: ProgressJobs) -> None:
    progress_jobs.restart()
    progress_jobs.run_due()


@then(parsers.parse("задача ходу пошуку виконана разів: {count:d}"))
def progress_job_ran(progress_jobs: ProgressJobs, count: int) -> None:
    assert progress_jobs.executed == count


@then("повідомлення про хід пошуку нема")
def no_progress_message(messenger: FakeMessenger) -> None:
    assert _progress(messenger) == []


@then(parsers.parse('повідомлення про хід пошуку для "{query}" каже "{line}"'))
def progress_says(messenger: FakeMessenger, query: str, line: str) -> None:
    _, sent = _the_progress(messenger)
    assert sent.title == f"⏳ {query}"
    edits = _progress_edits(messenger)
    assert (edits[-1] if edits else sent.text) == line


@then("повідомлення про хід пошуку надіслано один раз і воно без кнопки «🔎 Знайти»")
def progress_without_button(messenger: FakeMessenger) -> None:
    _, sent = _the_progress(messenger)
    assert sent.keyboard_button is None
    assert sent.buttons == ()


@then(parsers.parse("повідомлення про хід пошуку правили разів: {count:d}"))
def progress_edited_times(messenger: FakeMessenger, count: int) -> None:
    assert len(_progress_edits(messenger)) == count


@then(
    parsers.parse(
        'повідомлення «шукаю» для "{query}" не правили й воно з кнопкою «🔎 Знайти»'
    )
)
def ack_kept_with_button(messenger: FakeMessenger, query: str) -> None:
    ack_id, ack = _ack(messenger)
    assert ack.text == f"Зрозумів, шукаю {query}"
    assert ack.keyboard_button == FIND_BUTTON
    assert ack_id not in [sent.id for sent, _ in messenger.edits]


@then("у чаті лише «шукаю» і одне повідомлення про хід пошуку")
def only_ack_and_progress(messenger: FakeMessenger) -> None:
    assert [m.title.startswith("⏳ ") for m in messenger.sent] == [False, True]
    assert messenger.sent[0].title == ACK_TITLE


@then(parsers.parse("задач ходу пошуку в черзі: {count:d}"))
def progress_jobs_queued(
    portal: BlockingPortal, engine: AsyncEngine, count: int
) -> None:
    rows = _rows(
        portal,
        engine,
        "SELECT id FROM jobs WHERE kind = 'search_progress' AND state = 'queued'",
    )
    assert len(rows) == count


@given("Telegram не приймає повідомлень")
@when("Telegram не приймає повідомлень")
def telegram_refuses(messenger: FakeMessenger) -> None:
    messenger.unavailable = True


@when("Telegram знову приймає повідомлення")
def telegram_accepts(messenger: FakeMessenger) -> None:
    messenger.unavailable = False


@when(parsers.parse("воркер перевіряє роздач: {count:d}, а годинник стоїть"))
def checks_with_stopped_clock(
    portal: BlockingPortal, jobs: SearchJobs, clock: FakeClock, count: int
) -> None:
    """Фейковий TorrServer посуває годинник, поки перевіряє: тут час міряє лише тест."""
    advance = clock.advance
    clock.advance = lambda delta: clock.now()  # type: ignore[method-assign]
    try:
        for _ in range(count):
            portal.call(jobs.run_check, portal.call(jobs.claim_check))
    finally:
        clock.advance = advance  # type: ignore[method-assign]


# --- Той самий запит бере готовий пошук (features/search_reuse*.feature) ---


def _results_now(messenger: FakeMessenger) -> list[str]:
    """Текст кожного повідомлення з результатом пошуку з урахуванням правок."""
    texts: list[str] = []
    for number, message in enumerate(messenger.sent, 1):
        if not _is_result(message):
            continue
        edits = [
            c.text for sent, c in messenger.edits if sent.id == f"m{number}" and c.text
        ]
        texts.append(edits[-1] if edits else message.text)
    return texts


@when(parsers.parse('людина "{chat_user_id}" шукає з борди "{query}"'))
def searches_from_board(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    ids: SequentialIds,
    clock: FakeClock,
    chat_user_id: str,
    query: str,
) -> None:
    async def find() -> UserId | None:
        async with uow() as tx:
            user = await tx.users.find_by_chat_user_id(ChatUserId(chat_user_id))
        return None if user is None else user.id

    user_id = portal.call(find)
    assert user_id is not None
    start = StartSearch(messenger=messenger, queue=queue, ids=ids, clock=clock)
    portal.call(start.execute, query, user_id, Channel.BOARD)


@then(
    parsers.re(
        r"кожного з них у результатах пошуку тегнули по одному разу: (?P<people>.+)$"
    )
)
def results_tag_once(
    portal: BlockingPortal,
    engine: AsyncEngine,
    messenger: FakeMessenger,
    people: str,
) -> None:
    """Порядок, у якому доходять результати тих, хто чекав, не визначений."""
    results = [m for m in messenger.sent if _is_result(m)]
    assert sorted(_tagged(portal, engine, results)) == sorted(_quoted(people))


@then(parsers.parse("результатів пошуку в чаті: {count:d}"))
def results_in_chat(messenger: FakeMessenger, count: int) -> None:
    assert len(_results_now(messenger)) == count


@then("тексти результатів збігаються")
def results_match(messenger: FakeMessenger) -> None:
    texts = _results_now(messenger)
    assert len(texts) >= 2, "результатів менше двох"
    assert len(set(texts)) == 1, texts


@then(parsers.parse("в черзі чекає задач пошуку: {count:d}"))
def search_jobs_waiting(
    portal: BlockingPortal, engine: AsyncEngine, count: int
) -> None:
    rows = _rows(
        portal, engine, "SELECT id FROM jobs WHERE kind = 'search' AND state = 'queued'"
    )
    assert len(rows) == count


# --- Одна активна роздача фільму чи сезону (features/stream_replace*.feature) ---


@given(parsers.parse('файли роздачі "{link}" — сезон {season:d}, серії {episodes}'))
def season_episode_files(
    streamer: FakeStreamer, link: str, season: int, episodes: str
) -> None:
    streamer.files_by_hash[info_hash_of(link)] = [
        TorrentFile(n, 900 * 1024**2, f"Dune/Dune.S{season:02d}E{n:02d}.1080p.mkv")
        for n in (int(part) for part in episodes.split(","))
    ]


@then(parsers.re(r"у TorrServer лише торенти: (?P<links>.+)$"))
def only_torrents(streamer: FakeStreamer, links: str) -> None:
    wanted = sorted(info_hash_of(link) for link in _quoted(links))
    assert sorted(streamer.torrents) == wanted


def _hash_rows(
    portal: BlockingPortal, engine: AsyncEngine, sql: str, link: str
) -> list[tuple[object, ...]]:
    async def read() -> list[tuple[object, ...]]:
        async with engine.connect() as conn:
            result = await conn.execute(text(sql), {"hash": info_hash_of(link)})
            return [tuple(row) for row in result]

    return portal.call(read)


@given(parsers.parse('у журналі до роздачі "{link}" додано нотатку "{note}"'))
def note_added(
    portal: BlockingPortal, engine: AsyncEngine, link: str, note: str
) -> None:
    async def write() -> None:
        async with engine.begin() as conn:
            await conn.execute(
                text("UPDATE views SET note = :note WHERE info_hash = :hash"),
                {"note": note, "hash": info_hash_of(link)},
            )

    portal.call(write)


@then(parsers.parse("в журналі {count:d} записи"))
def journal_count(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    assert _rows(portal, engine, "SELECT count(*) FROM views") == [(count,)]


@then(parsers.parse('нотатка запису роздачі "{link}" у журналі — "{note}"'))
def journal_note(
    portal: BlockingPortal, engine: AsyncEngine, link: str, note: str
) -> None:
    rows = _hash_rows(
        portal, engine, "SELECT note FROM views WHERE info_hash = :hash", link
    )
    assert rows == [(note,)]


def _title_card(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
) -> TitleCard:
    wall = BuildWall(uow=uow, streamer=streamer, downloads=downloads)

    async def build() -> TitleCard:
        page = await wall.execute(offset=0, limit=50)
        assert len(page.items) == 1
        return await BuildTitle(uow=uow, wall=wall).execute(page.items[0].id)

    return portal.call(build)


@then(parsers.parse('на картці одна активна роздача "{link}"'))
def one_active(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    link: str,
) -> None:
    card = _title_card(portal, uow, streamer, downloads)
    assert [r.hash for r in card.releases if not r.replaced] == [info_hash_of(link)]


@then(parsers.re(r"на картці одна активна роздача з двох: (?P<links>.+)$"))
def one_active_of_two(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    links: str,
) -> None:
    card = _title_card(portal, uow, streamer, downloads)
    active = [r.hash for r in card.releases if not r.replaced]
    assert len(active) == 1
    assert active[0] in {info_hash_of(link) for link in _quoted(links)}


@then(parsers.re(r"у TorrServer лише одна з роздач: (?P<links>.+)$"))
def only_one_of(streamer: FakeStreamer, links: str) -> None:
    assert len(streamer.torrents) == 1
    assert set(streamer.torrents) <= {info_hash_of(link) for link in _quoted(links)}


@then(parsers.parse('на картці роздача "{link}" замінена й не вважається доступною'))
def card_replaced(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    link: str,
) -> None:
    card = _title_card(portal, uow, streamer, downloads)
    (release,) = [r for r in card.releases if r.hash == info_hash_of(link)]
    assert release.replaced is True
    assert release.streaming is False


@then(parsers.parse('на картці роздача "{link}" доступна'))
def card_available(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    streamer: FakeStreamer,
    downloads: FakeDownloads,
    link: str,
) -> None:
    card = _title_card(portal, uow, streamer, downloads)
    (release,) = [r for r in card.releases if r.hash == info_hash_of(link)]
    assert release.replaced is False
    assert release.streaming is True
    assert card.item.available is True


@given(parsers.parse('лінк роздачі "{link}" не віддається'))
def dead_release_link(streamer: FakeStreamer, link: str) -> None:
    streamer.dead_links.add(link)


@given("TorrServer не прибирає торенти")
def remove_fails(streamer: FakeStreamer) -> None:
    streamer.remove_fails = True


@when("TorrServer знову прибирає торенти")
def remove_works(streamer: FakeStreamer) -> None:
    streamer.remove_fails = False


def _journal_text(
    portal: BlockingPortal, engine: AsyncEngine, uow: UnitOfWorkFactory, link: str
) -> str:
    ((view_id,),) = _hash_rows(
        portal, engine, "SELECT id FROM views WHERE info_hash = :hash", link
    )

    async def read() -> str:
        async with uow() as tx:
            card = await tx.viewing.journal_card(view_id)  # type: ignore[arg-type]
        assert card is not None
        return render_journal_card(card, UTC)

    return portal.call(read)


@then(parsers.parse('у журналі запис роздачі "{link}" містить "{fragment}"'))
def journal_has(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    link: str,
    fragment: str,
) -> None:
    assert fragment in _journal_text(portal, engine, uow, link)


@then(parsers.parse('у журналі запис роздачі "{link}" не містить "{fragment}"'))
def journal_lacks(
    portal: BlockingPortal,
    engine: AsyncEngine,
    uow: UnitOfWorkFactory,
    link: str,
    fragment: str,
) -> None:
    assert fragment not in _journal_text(portal, engine, uow, link)


@when("воркер повторює прибирання")
def run_cleanup(
    stream_setup: StreamSetup,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    media_server: FakeMediaServer,
    works: LinkWork,
    portal: BlockingPortal,
) -> None:
    job = portal.call(_claim, queue, STREAM_CLEANUP_JOB)
    use_case = _stream_release(
        stream_setup,
        uow,
        messenger,
        queue,
        clock,
        catalog,
        streamer,
        media_server,
        works,
    )
    portal.call(use_case.cleanup, job.payload)


@when("воркер виконує стрім ще раз")
def run_stream_again(run_stream: Callable[..., None]) -> None:
    run_stream(again=True)


@when(
    "людина ставить роздачу на стрім, але воркер падає після запису .strm, "
    "не встигнувши записати журнал"
)
def stream_and_crash(
    portal: BlockingPortal,
    clicks: HandleChatClick,
    messenger: FakeMessenger,
    run_stream: Callable[..., None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _click(portal, clicks, _first_pick(messenger, Action.STREAM))

    async def crash(*_: object, **__: object) -> bool:
        raise RuntimeError("воркер упав")

    with monkeypatch.context() as patch:
        patch.setattr(SqlAlchemyViewingRepository, "add_view", crash)
        with pytest.raises(RuntimeError, match="воркер упав"):
            run_stream()


@when("дві нові роздачі одночасно замінюють поточну")
def two_replacements(
    stream_setup: StreamSetup,
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: FakeClock,
    catalog: FakeCatalog,
    streamer: FakeStreamer,
    media_server: FakeMediaServer,
    works: LinkWork,
    clicks: HandleChatClick,
    portal: BlockingPortal,
) -> None:
    search = _buttons(messenger)[0].args["search"]
    for number in (1, 2):  # другий може бути схований як дубль: кнопки в нього нема
        args = {"search": search, "n": number}
        _click(portal, clicks, Button(str(number), Action.STREAM, args))
    jobs = [portal.call(_claim, queue, STREAM_JOB) for _ in range(2)]
    use_case = _stream_release(
        stream_setup,
        uow,
        messenger,
        queue,
        clock,
        catalog,
        streamer,
        media_server,
        works,
    )

    async def both() -> None:
        await asyncio.gather(*(use_case.execute(job.payload) for job in jobs))

    portal.call(both)


# --- одна версія на телевізорі ---


@pytest.fixture
def dl_root(tmp_path: Path) -> Path:
    root = tmp_path / "downloads"
    (root / "movies").mkdir(parents=True)
    (root / "shows").mkdir()
    return root


@pytest.fixture
def one_version(
    uow: UnitOfWorkFactory,
    catalog: FakeCatalog,
    queue: PostgresJobQueue,
    clock: FakeClock,
    downloads: FakeDownloads,
    media_server: FakeMediaServer,
    stream_setup: StreamSetup,
    dl_root: Path,
) -> OneVersion:
    return OneVersion(
        viewing=uow,
        catalog=catalog,
        downloads=downloads,
        media_server=media_server,
        queue=queue,
        clock=clock,
        library=FilesystemStrmLibrary(str(stream_setup.root)),
        files=FfmpegFiles(downloads_dir=str(dl_root), save_path=str(dl_root)),
        folder=FilesystemDownloadsFolder(str(dl_root), str(dl_root)),
    )


def _disk_files(root: Path) -> list[str]:
    return sorted(
        str(path.relative_to(root))
        for path in root.rglob("*")
        if path.is_file() and not path.name.startswith(".")
    )


def _put_download(
    downloads: FakeDownloads,
    dl_root: Path,
    link: str,
    paths: list[str],
    *,
    progress: float,
) -> None:
    """Файли скачування на диску й торент qBittorrent з ними."""
    info_hash = info_hash_of(link)
    files = [dl_root / path for path in paths]
    for file in files:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(b"video")
    item = downloads.items[info_hash]
    folder = files[0] if len(files) == 1 else Path(os.path.commonpath(files))
    downloads.files[info_hash] = files
    downloads.put(
        info_hash,
        name=item.name,
        category=item.category,
        progress=progress,
        size=item.size or 20 * GB,
        content_path=str(folder),
    )


def _watch_download(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
    one_version: OneVersion,
) -> None:
    clock.advance(CHECK_EVERY)
    watch = WatchDownload(
        downloads=downloads,
        messenger=messenger,
        queue=queue,
        clock=clock,
        media_server=media_server,
        viewing=uow,
        one_version=one_version,
    )
    job = portal.call(_claim, queue, READY_JOB)
    portal.call(watch.execute, job.payload)


class _Watch:
    """Усе, що треба, щоб воркер перевірив готовність скачування."""

    def __init__(self, **parts: Any) -> None:
        self.parts = parts

    def __call__(self) -> None:
        _watch_download(**self.parts)


@pytest.fixture
def watch_download(
    portal: BlockingPortal,
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    downloads: FakeDownloads,
    messenger: FakeMessenger,
    media_server: FakeMediaServer,
    one_version: OneVersion,
) -> _Watch:
    return _Watch(
        portal=portal,
        uow=uow,
        queue=queue,
        clock=clock,
        downloads=downloads,
        messenger=messenger,
        media_server=media_server,
        one_version=one_version,
    )


@given(parsers.parse('скачування "{link}" докачалось, фільм "{name}"'))
@when(parsers.parse('скачування "{link}" докачалось, фільм "{name}"'))
def movie_download_done(
    downloads: FakeDownloads,
    dl_root: Path,
    watch_download: _Watch,
    link: str,
    name: str,
) -> None:
    _put_download(downloads, dl_root, link, [f"movies/{name}"], progress=1.0)
    watch_download()


def _season_paths(seasons: str) -> list[str]:
    paths = []
    for part in seasons.split(" і сезон "):
        head, _, episodes = part.removeprefix("сезон ").partition(", серії ")
        paths += [
            f"shows/Dune Prophecy/Dune.Prophecy.S{int(head):02d}E{int(n):02d}.mkv"
            for n in episodes.split(",")
        ]
    return paths


@given(parsers.re(r'скачування "(?P<link>[^"]+)" докачалось, (?P<seasons>сезон .+)$'))
@when(parsers.re(r'скачування "(?P<link>[^"]+)" докачалось, (?P<seasons>сезон .+)$'))
def season_download_done(
    downloads: FakeDownloads,
    dl_root: Path,
    watch_download: _Watch,
    link: str,
    seasons: str,
) -> None:
    _put_download(downloads, dl_root, link, _season_paths(seasons), progress=1.0)
    watch_download()


@when(parsers.parse('скачування "{link}" дійшло до {percent:d}%'))
def download_halfway(
    downloads: FakeDownloads,
    dl_root: Path,
    watch_download: _Watch,
    link: str,
    percent: int,
) -> None:
    _put_download(
        downloads, dl_root, link, ["movies/Dune.2021.mkv"], progress=percent / 100
    )
    watch_download()


@when(parsers.parse('скачування "{link}" впало з помилкою qBittorrent'))
def download_errored(
    downloads: FakeDownloads, watch_download: _Watch, link: str
) -> None:
    item = downloads.items[info_hash_of(link)]
    downloads.put(
        item.info_hash,
        name=item.name,
        category=item.category,
        progress=1.0,
        content_path=item.content_path,
        state=TorrentState.ERROR,
    )
    watch_download()


@when(parsers.parse('скачування "{link}" докачалось, але файлів на диску нема'))
def download_done_without_files(
    downloads: FakeDownloads, dl_root: Path, watch_download: _Watch, link: str
) -> None:
    item = downloads.items[info_hash_of(link)]
    downloads.put(
        item.info_hash,
        name=item.name,
        category=item.category,
        progress=1.0,
        content_path=str(dl_root / "movies" / "Dune.2021.mkv"),
    )
    watch_download()


@when(parsers.parse('файли скачування "{link}" зʼявились: фільм "{name}"'))
def files_appeared(
    downloads: FakeDownloads, dl_root: Path, link: str, name: str
) -> None:
    file = dl_root / "movies" / name
    file.write_bytes(b"video")
    downloads.files[info_hash_of(link)] = [file]


@given(parsers.parse('людина прибрала торент "{link}", лишивши файли'))
def torrent_dropped_files_kept(
    portal: BlockingPortal, uow: UnitOfWorkFactory, downloads: FakeDownloads, link: str
) -> None:
    info_hash = info_hash_of(link)
    item = downloads.items.pop(info_hash)
    downloads.files.pop(info_hash, None)
    portal.call(
        functools.partial(mark_files, uow, info_hash, kept=True, path=item.content_path)
    )


@given(parsers.parse('торент "{link}" тепер у категорії "{category}"'))
def torrent_category_changed(
    downloads: FakeDownloads, link: str, category: str
) -> None:
    item = downloads.items[info_hash_of(link)]
    downloads.put(
        item.info_hash,
        name=item.name,
        category=category,
        progress=item.progress,
        content_path=item.content_path,
    )


@given(parsers.parse('у Jellyfin зараз дивляться "{name}"'))
def watching_now(media_server: FakeMediaServer, name: str) -> None:
    media_server.playing = {name}


@when("у Jellyfin закінчили дивитися")
def watching_done(media_server: FakeMediaServer) -> None:
    media_server.playing = set()


@when("воркер повторює перевірку версій")
def run_one_version_again(
    portal: BlockingPortal, queue: PostgresJobQueue, one_version: OneVersion
) -> None:
    job = portal.call(_claim, queue, ONE_VERSION_JOB)
    portal.call(one_version.execute, job.payload)


@then(parsers.re(r"на диску скачувань лише файли: (?P<files>.+)$"))
def disk_files(dl_root: Path, files: str) -> None:
    assert _disk_files(dl_root) == sorted(_quoted(files))


@then("на диску скачувань нема файлів")
def disk_empty(dl_root: Path) -> None:
    assert _disk_files(dl_root) == []


@then(parsers.parse('у qBittorrent є торент "{link}"'))
def qbit_has(downloads: FakeDownloads, link: str) -> None:
    assert info_hash_of(link) in downloads.items


@then(parsers.parse('у qBittorrent нема торента "{link}"'))
def qbit_lacks(downloads: FakeDownloads, link: str) -> None:
    assert info_hash_of(link) not in downloads.items


@then(
    parsers.parse(
        'надіслано питання про заміну скачаної версії з кнопками "{yes}" та "{no}"'
    )
)
def replace_question(messenger: FakeMessenger, yes: str, no: str) -> None:
    message = messenger.sent[-1]
    assert "скачана версія" in message.text
    assert "видалено" in message.text
    assert [b.text for row in message.buttons for b in row] == [yes, no]


@then("стрім не поставлено в чергу")
def no_stream_queued(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _rows(portal, engine, "SELECT 1 FROM jobs WHERE kind = 'stream'") == []


@then("перевірку версій заплановано")
def one_version_planned(portal: BlockingPortal, engine: AsyncEngine) -> None:
    assert _rows(
        portal,
        engine,
        "SELECT 1 FROM jobs WHERE kind = 'one_version' AND state = 'queued'",
    )


@given("задачу стріму в черзі поставлено з власного .torrent")
def stream_job_from_torrent_file(portal: BlockingPortal, engine: AsyncEngine) -> None:
    _rewrite(
        portal,
        engine,
        "UPDATE jobs SET payload ="
        " jsonb_set(payload, '{torrent_file}', to_jsonb(CAST(:value AS text)))"
        " WHERE kind = 'stream' AND state = 'queued'",
        "file",
    )


@then(
    parsers.re(
        r"у журналі сезон (?P<season>\d+): є (?P<have>\d+)"
        r"(?: з (?P<total>\d+) серій| серій, скільки всього невідомо)"
        r', (?P<what>посилання оновлюване|причина "[a-z_]+")'
    ),
    converters={"season": int, "have": int},
)
def journal_progress(
    portal: BlockingPortal,
    engine: AsyncEngine,
    season: int,
    have: int,
    total: str | None,
    what: str,
) -> None:
    async def read() -> list[SeasonProgress | None]:
        async with unit_of_work_factory(engine)() as tx:
            found = await tx.wall.releases([info_hash_of("series")])
            return [release.progress for release in found]

    url, block = (
        (topic_url("series"), "")
        if what == "посилання оновлюване"
        else ("", what.split('"')[1])
    )
    assert portal.call(read) == [
        SeasonProgress(
            season=season,
            have=have,
            total=None if total is None else int(total),
            update_url=url,
            block=block,
        )
    ]
