"""Composition root: єдине місце, де конкретні реалізації з'єднуються з портами.

Контейнер тримає налаштування й ФАБРИКИ, а не спільні stateful-обʼєкти на кшталт
сесій БД: unit of work створюється заново на кожну операцію.
"""

import asyncio
import logging
import secrets
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncEngine

from application.account.desk import AccountDesk
from application.board.author import BoardAuthor
from application.board.catalog_search import SearchCatalog
from application.board.note import PlayedNotes, TitleNotes
from application.board.notice_actions import NoticeActions
from application.board.notices import BoardNotices
from application.board.play import BuildPlay
from application.board.remove import RemoveRelease
from application.board.title import BuildTitle
from application.board.wall import BuildWall
from application.chat.broadcast import Broadcast, ChannelDelivery
from application.chat.find_question import FindQuestion
from application.chat.keyboard_return import KeyboardReturn, ReturningQuestioner
from application.chat.use_cases import HandleChatClick, HandleChatMessage
from application.dots.sync import SyncPosterDots
from application.download.add import DownloadRelease
from application.download.remove import DownloadClicks, RemoveDownload
from application.download.space import SpaceLeft
from application.download.watch import WatchDownload
from application.library_refresh import RefreshLibraries
from application.now.remove import NowClicks, RemoveStream
from application.now.show import NowList
from application.one_version import OneVersion
from application.played.record import RecordPlayback
from application.ports.account import ServiceProbe
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.media import TitleCatalog
from application.ports.messenger import (
    Messenger,
    MessengerUnavailable,
    OutgoingMessage,
    Questioner,
)
from application.ports.metrics import DependencyProbe, MetricsSources, ServiceSources
from application.prowlarr_board.access import BoardAccess
from application.prowlarr_board.board import ProwlarrBoard, ProwlarrLogin
from application.qbittorrent_board.board import QBittorrentBoard, QBittorrentLogin
from application.remux.run import AutoRemux
from application.search.check import CheckFile, SearchCheck
from application.search.clicks import SearchClicks
from application.search.desk import SearchDesk
from application.search.owned import OwnedLookup
from application.search.progress import SearchProgress
from application.search.run import DeliverSearch, RunSearch
from application.search.selection import TitleLookup
from application.search.start import StartSearch
from application.search.title_pick import TitlePick
from application.search.trackers import EnabledTrackers
from application.series.check import CheckSeries, ScanSeries
from application.series.follow import FollowSeries
from application.series.register import RegisterSeries
from application.series.show import SeriesList
from application.series.stale import StaleQuestion
from application.settings.board import SettingsBoard
from application.settings.desk import SettingsDesk
from application.settings.profile import LiveProfile
from application.settings.trackers import TrackerBoard
from application.stream.measure import MeasureSpeed
from application.stream.run import StreamRelease
from application.temporary_torrents import TemporaryTorrents
from application.torrent_file.desk import TorrentFileDesk
from application.torrent_file.measure import CleanTorrentFile, MeasureTorrentFile
from application.torrent_file.start import StartTorrentFile
from application.torrent_file.stored import StoredTorrentFiles
from application.waitlist.add import AddToWaitlist
from application.waitlist.auto import AutoAdd
from application.waitlist.auto_done import AutoDone
from application.waitlist.check import DeliverWait, ScanWaitlist, WaitSearch
from application.waitlist.clicks import WaitClicks
from application.waitlist.closing import Closing
from application.waitlist.desk import WaitDesk
from application.waitlist.fulfil import FulfilWait
from application.waitlist.replaceable import Replaceable
from application.waitlist.show import WaitList
from application.watched.clicks import WatchedClicks
from application.watched.journal import LogList
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from application.works.genres import BackfillGenres
from application.works.link import LinkWork
from application.works.poster import FetchPoster, WorkPoster
from bootstrap.catalog import build_catalog
from bootstrap.settings import Settings
from domain.identity.channel import Channel
from infrastructure.account.probe import HttpServiceProbe
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.clock import SystemClock
from infrastructure.concurrency import AsyncioConcurrently
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.ids import UuidGenerator
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.library.downloads import FilesystemDownloadsFolder
from infrastructure.library.strm import FilesystemStrmLibrary
from infrastructure.media.jellyfin import Jellyfin
from infrastructure.media.jellyfin_images import JellyfinImages
from infrastructure.media.jellyfin_playback import JellyfinPlayback
from infrastructure.media.poster_dot import PillowPosterDot
from infrastructure.media.posters import HttpPosters
from infrastructure.media.prowlarr import ProwlarrIndex
from infrastructure.media.prowlarr_web import ProwlarrWebSession
from infrastructure.media.qbittorrent_web import QBittorrentWebSession
from infrastructure.metrics.collect import CollectMetrics
from infrastructure.metrics.database import PostgresMetricsDatabase
from infrastructure.metrics.dependencies import HttpDependency
from infrastructure.metrics.server import ProcServer
from infrastructure.metrics.storage import DownloadsDisk
from infrastructure.metrics.systemd import SystemdApps
from infrastructure.metrics.watch_record import JsonWatchRecord
from infrastructure.probe.ffprobe import Ffprobe
from infrastructure.remux.ffmpeg import FfmpegFiles
from infrastructure.setup.torrserver_watch import HttpActiveTorrents
from infrastructure.telegram.identity import TelegramBotIdentity
from infrastructure.telegram.messenger import TelegramMessenger
from infrastructure.torrents.qbittorrent import QBittorrentDownloads
from infrastructure.torrents.torrserver import TorrServer

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    # Пул з'єднань — один на застосунок; закривається в lifespan (bootstrap.api).
    engine: AsyncEngine
    unit_of_work: UnitOfWorkFactory
    clock: Clock
    job_queue: JobQueue
    settings_desk: SettingsDesk
    # Канал чату (свій бот Telegram) сам по собі. Use case-и шлють
    # через `Broadcast`, що розсилає в нього й на борду.
    # `None` — зовнішнього каналу нема, slate працює лише з бордою.
    messenger: Messenger | None
    delivery: ChannelDelivery | None
    board_author: BoardAuthor
    account_desk: AccountDesk
    settings_board: SettingsBoard
    tracker_board: TrackerBoard
    prowlarr_board: ProwlarrBoard
    qbittorrent_board: QBittorrentBoard
    # Use case-и без власного стану: UoW створюється на кожну операцію.
    handle_chat_message: HandleChatMessage
    handle_chat_click: HandleChatClick
    run_search: RunSearch
    search_desk: SearchDesk
    search_check: SearchCheck
    deliver_search: DeliverSearch
    search_progress: SearchProgress
    keyboard_return: KeyboardReturn
    stream_release: StreamRelease
    measure_speed: MeasureSpeed
    download_release: DownloadRelease
    watch_download: WatchDownload
    now_list: NowList
    remove_stream: RemoveStream
    remove_download: RemoveDownload
    refresh_libraries: RefreshLibraries
    auto_remux: AutoRemux | None  # без теки скачувань авторемуксу нема
    one_version: OneVersion
    scan_waitlist: ScanWaitlist
    check_waiting: WaitSearch
    deliver_wait: DeliverWait
    auto_done: AutoDone
    scan_series: ScanSeries
    check_series: CheckSeries
    stale_question: StaleQuestion
    follow_series: FollowSeries
    record_playback: RecordPlayback
    fetch_poster: FetchPoster
    backfill_genres: BackfillGenres
    poster_dots: SyncPosterDots
    work_poster: WorkPoster
    board_wall: BuildWall
    board_title: BuildTitle
    board_play: BuildPlay
    title_notes: TitleNotes
    board_remove: RemoveRelease
    board_notices: BoardNotices
    notice_actions: NoticeActions
    wait_desk: WaitDesk
    catalog_search: SearchCatalog
    torrent_files: TorrentFileDesk
    measure_torrent_file: MeasureTorrentFile
    clean_torrent_file: CleanTorrentFile
    collect_metrics: CollectMetrics


def system_metrics() -> MetricsSources:
    return MetricsSources(
        apps=SystemdApps(), server=ProcServer(), watch=JsonWatchRecord()
    )


def _downloads_files(
    settings: Settings,
) -> tuple[FfmpegFiles | None, FilesystemDownloadsFolder | None]:
    """Файли скачувань очима worker; без теки скачувань їх нема."""
    if not settings.downloads_dir:
        return None, None
    return (
        FfmpegFiles(
            downloads_dir=settings.downloads_dir, save_path=settings.qbit_save_path
        ),
        FilesystemDownloadsFolder(settings.downloads_dir, settings.qbit_save_path),
    )


def build_container(settings: Settings) -> Container:
    # Engine лінивий: з'єднання відкриваються при першому запиті, не тут.
    engine = create_engine(settings.database_url.get_secret_value())
    unit_of_work = unit_of_work_factory(engine)
    clock = SystemClock()
    channel_messenger = build_messenger(settings, unit_of_work, clock)
    chat_channel = _channel_of(settings)
    access_log = LoggingAccessLog()
    queue = PostgresJobQueue(engine, clock)
    check_every = timedelta(seconds=settings.download_check_seconds)
    settings_desk = SettingsDesk(uow=unit_of_work, clock=clock)
    # Ліміт місця й профіль ТВ читаються з бази щоразу: зміна діє без перезапуску (docs/setup.md).
    # Вільне місце на диску, крім ліміту, перевіряє саме скачування (application/download/add.py).
    profile = LiveProfile(settings_desk)
    delivery = (
        None
        if channel_messenger is None or chat_channel is None
        else ChannelDelivery(
            uow=unit_of_work,
            messenger=channel_messenger,
            channel=chat_channel,
            queue=queue,
            clock=clock,
            retry_base=timedelta(seconds=settings.delivery_retry_base_seconds),
        )
    )
    messenger = Broadcast(
        uow=unit_of_work, ids=UuidGenerator(), clock=clock, delivery=delivery
    )
    catalog = build_catalog(settings, engine)
    stored_files = StoredTorrentFiles(uow=unit_of_work)
    torrserver = TorrServer(
        base_url=str(settings.torrserver_url),
        prowlarr_url=str(settings.prowlarr_url),
        api_key=settings.prowlarr_api_key.get_secret_value(),
        stored=stored_files.content,
    )
    qbittorrent = QBittorrentDownloads(
        base_url=str(settings.qbit_url),
        user=settings.qbit_user,
        password=settings.qbit_password.get_secret_value(),
        save_path=settings.qbit_save_path,
    )
    owned = OwnedLookup(streamer=torrserver, downloads=qbittorrent)
    jellyfin = Jellyfin(
        base_url=str(settings.jellyfin_url),
        api_key=settings.jellyfin_api_key.get_secret_value(),
    )
    media_files, downloads_folder = _downloads_files(settings)
    auto_remux = (
        None
        if media_files is None
        else AutoRemux(
            remuxes=unit_of_work,
            downloads=qbittorrent,
            files=media_files,
            probe=Ffprobe(protocols="file"),
            media_server=jellyfin,
            messenger=messenger,
            queue=queue,
            clock=clock,
            settings=settings_desk,
        )
    )
    temporary_torrents = TemporaryTorrents(asyncio.Lock())
    check_file = CheckFile(
        streamer=torrserver,
        probe=Ffprobe(),
        owned=owned,
        clock=clock,
        profile=profile,
        temporary=temporary_torrents,
        speed_seconds=settings.speed_measure_seconds,
        catalog=catalog,
        read_files=unit_of_work,
    )
    now_list = NowList(
        streamer=torrserver,
        downloads=qbittorrent,
        messenger=messenger,
        queue=queue,
        clock=clock,
        remuxes=unit_of_work if settings.downloads_dir else None,
    )
    waitlist = WaitList(uow=unit_of_work, messenger=messenger)
    prowlarr_index = ProwlarrIndex(
        base_url=str(settings.prowlarr_url),
        api_key=settings.prowlarr_api_key.get_secret_value(),
        timeout=settings.prowlarr_timeout_seconds,
    )
    run_search = RunSearch(
        uow=unit_of_work,
        index=EnabledTrackers(index=prowlarr_index, settings=settings_desk),
        catalog=catalog,
        messenger=messenger,
        clock=clock,
        profile=profile,
        queue=queue,
        owned=owned,
        concurrently=AsyncioConcurrently(),
        trackers=prowlarr_index,
    )
    link_work = LinkWork(uow=unit_of_work, ids=UuidGenerator(), queue=queue)
    library = FilesystemStrmLibrary(settings.strm_dir) if settings.strm_dir else None
    one_version = OneVersion(
        viewing=unit_of_work,
        catalog=catalog,
        downloads=qbittorrent,
        media_server=jellyfin,
        queue=queue,
        clock=clock,
        library=library,
        files=media_files,
        folder=downloads_folder,
    )
    played_notes = PlayedNotes()
    watched_list = WatchedList(
        uow=unit_of_work,
        messenger=messenger,
        zone=ZoneInfo(settings.timezone),
        titles=played_notes,
    )
    watched_notes = WatchedNotes(
        uow=unit_of_work,
        messenger=messenger,
        clock=clock,
        titles=played_notes,
        questioner=_returning_questioner(channel_messenger, queue, clock),
    )
    log_list = LogList(
        uow=unit_of_work, messenger=messenger, zone=ZoneInfo(settings.timezone)
    )
    series_list = SeriesList(
        uow=unit_of_work, messenger=messenger, zone=ZoneInfo(settings.timezone)
    )
    stale_question = StaleQuestion(
        uow=unit_of_work, messenger=messenger, streamer=torrserver, clock=clock
    )
    stream_base = str(settings.stream_base_url or "").rstrip("/")
    start_torrent_file = StartTorrentFile(
        uow=unit_of_work,
        messenger=messenger,
        queue=queue,
        clock=clock,
        ids=UuidGenerator(),
        profile=profile,
    )

    add_to_waitlist = AddToWaitlist(
        uow=unit_of_work,
        catalog=catalog,
        messenger=messenger,
        clock=clock,
        ids=UuidGenerator(),
        settings=settings_desk,
    )
    search_space = SpaceLeft(
        viewing=unit_of_work, downloads=qbittorrent, profile=profile
    )
    auto_done = AutoDone(
        uow=unit_of_work,
        viewing=unit_of_work,
        messenger=messenger,
        clock=clock,
        downloads=qbittorrent,
        media_server=jellyfin,
        files=media_files,
        playback=JellyfinPlayback(
            base_url=str(settings.jellyfin_url),
            api_key=settings.jellyfin_api_key.get_secret_value(),
        ),
        queue=queue,
        library=library,
        one_version=one_version,
        streamer=torrserver,
    )
    title_pick = build_title_pick(catalog, unit_of_work, messenger, queue, clock)
    search_clicks = SearchClicks(
        uow=unit_of_work,
        messenger=messenger,
        clock=clock,
        queue=queue,
        owned=owned,
        streamer=torrserver,
        ids=UuidGenerator(),
        waiting=add_to_waitlist,
        replacing=one_version,
    )

    async def added(payload: Mapping[str, JsonValue]) -> None:
        """Роздачу додано: її запис у листі очікування й збережений `.torrent` більше не потрібні."""
        await FulfilWait(uow=unit_of_work, done=auto_done)(payload)
        await stored_files.forget(payload)

    board_wall = BuildWall(uow=unit_of_work, streamer=torrserver, downloads=qbittorrent)
    board_title = BuildTitle(
        uow=unit_of_work,
        wall=board_wall,
        remuxes=unit_of_work,
        settings=settings_desk,
        catalog=catalog,
        clock=clock,
    )
    wait_clicks = WaitClicks(
        uow=unit_of_work,
        searches=unit_of_work,
        messenger=messenger,
        queue=queue,
        clock=clock,
        ids=UuidGenerator(),
        listing=waitlist,
        closing=Closing(uow=unit_of_work, messenger=messenger),
    )
    posters = HttpPosters(timeout=settings.catalog_timeout_seconds)
    return Container(
        settings=settings,
        engine=engine,
        unit_of_work=unit_of_work,
        clock=clock,
        job_queue=queue,
        settings_desk=settings_desk,
        messenger=channel_messenger,
        delivery=delivery,
        board_author=BoardAuthor(
            uow=unit_of_work, ids=UuidGenerator(), bootstrap=settings.bootstrap_users
        ),
        prowlarr_board=ProwlarrBoard(
            BoardAccess(clock, lambda: secrets.token_urlsafe(32)),
            ProwlarrWebSession(
                base_url=str(settings.prowlarr_url),
                timeout=settings.prowlarr_web_timeout_seconds,
            ),
            login=ProwlarrLogin(
                settings.prowlarr_user, settings.prowlarr_password.get_secret_value()
            ),
            proxy_port=settings.prowlarr_proxy_port,
        ),
        qbittorrent_board=QBittorrentBoard(
            BoardAccess(clock, lambda: secrets.token_urlsafe(32)),
            QBittorrentWebSession(
                base_url=str(settings.qbit_url),
                timeout=settings.qbit_web_timeout_seconds,
            ),
            login=QBittorrentLogin(
                settings.qbit_user, settings.qbit_password.get_secret_value()
            ),
            proxy_port=settings.qbit_proxy_port,
        ),
        settings_board=SettingsBoard(desk=settings_desk, directory=prowlarr_index),
        tracker_board=TrackerBoard(
            checks=prowlarr_index, settings=settings_desk, clock=clock
        ),
        account_desk=AccountDesk(
            version=settings.version,
            profile=profile,
            settings=settings_desk,
            downloads=qbittorrent,
            viewing=unit_of_work,
            telegram=_telegram_directory(settings),
            clock=clock,
            probes=_service_probes(settings),
        ),
        handle_chat_message=HandleChatMessage(
            start_search=StartSearch(
                messenger=messenger,
                queue=queue,
                ids=UuidGenerator(),
                clock=clock,
                titles=TitleLookup(catalog=catalog),
            ),
            title_pick=title_pick,
            now_list=now_list,
            waitlist=waitlist,
            watched_list=watched_list,
            series_list=series_list,
            watched_notes=watched_notes,
            log_view=log_list,
            find_question=build_find_question(
                channel_messenger, unit_of_work, queue, clock
            ),
            uow=unit_of_work,
            messenger=messenger,
            access_log=access_log,
            ids=UuidGenerator(),
            version=settings.version,
            channel=chat_channel,
        ),
        handle_chat_click=HandleChatClick(
            search_clicks=search_clicks,
            wait_clicks=wait_clicks,
            download_clicks=DownloadClicks(
                queue=queue,
                downloads=qbittorrent,
                messenger=messenger,
                clock=clock,
                viewing=unit_of_work,
                replaceable=Replaceable(uow=unit_of_work),
            ),
            now_clicks=NowClicks(
                streamer=torrserver,
                messenger=messenger,
                queue=queue,
                clock=clock,
                listing=now_list,
            ),
            watched_clicks=WatchedClicks(
                listing=watched_list, notes=watched_notes, journal=log_list
            ),
            series_list=series_list,
            series_stale=stale_question,
            title_pick=title_pick,
            uow=unit_of_work,
            messenger=messenger,
            access_log=access_log,
            ids=UuidGenerator(),
            version=settings.version,
            channel=chat_channel,
        ),
        run_search=run_search,
        search_desk=SearchDesk(
            uow=unit_of_work,
            queue=queue,
            ids=UuidGenerator(),
            clock=clock,
            owned=owned,
            clicks=search_clicks,
            waiting=add_to_waitlist,
            titles=TitleLookup(catalog=catalog),
            space=search_space,
            measure=check_file,
        ),
        search_check=SearchCheck(
            uow=unit_of_work,
            messenger=messenger,
            check_file=check_file,
            clock=clock,
            queue=queue,
            crashed=lambda error: logger.warning("Перевірка роздачі впала: %s", error),
            retried=lambda language, tried, succeeded: logger.info(
                "Друга спроба для 4K: мова %s, повторів %d, вдалося %d",
                language,
                tried,
                succeeded,
            ),
        ),
        deliver_search=DeliverSearch(
            uow=unit_of_work,
            messenger=messenger,
            space=search_space,
        ),
        keyboard_return=KeyboardReturn(uow=unit_of_work, messenger=channel_messenger),
        search_progress=SearchProgress(
            uow=unit_of_work,
            messenger=messenger,
            queue=queue,
            clock=clock,
            refused=lambda: logger.warning(
                "Хід пошуку не оновлено: канал не прийняв правку"
            ),
        ),
        stream_release=StreamRelease(
            searches=unit_of_work,
            viewing=unit_of_work,
            messenger=messenger,
            queue=queue,
            clock=clock,
            catalog=catalog,
            streamer=torrserver,
            library=library,
            stream_base=stream_base,
            media_server=jellyfin,
            series=RegisterSeries(
                uow=unit_of_work,
                catalog=catalog,
                clock=clock,
                settings=settings_desk,
            ),
            fulfilled=added,
            works=link_work,
            one_version=one_version,
            failed=auto_done.failed,
        ),
        measure_speed=MeasureSpeed(
            uow=unit_of_work, queue=queue, clock=clock, streamer=torrserver
        ),
        download_release=DownloadRelease(
            searches=unit_of_work,
            viewing=unit_of_work,
            messenger=messenger,
            queue=queue,
            clock=clock,
            catalog=catalog,
            streamer=torrserver,
            downloads=qbittorrent,
            profile=profile,
            temporary=temporary_torrents,
            remux=auto_remux,
            fulfilled=added,
            works=link_work,
            failed=auto_done.failed,
            turn=asyncio.Lock(),
            check_every=check_every,
        ),
        watch_download=WatchDownload(
            downloads=qbittorrent,
            messenger=messenger,
            queue=queue,
            clock=clock,
            media_server=jellyfin,
            viewing=unit_of_work,
            remux=auto_remux,
            one_version=one_version,
            activation=auto_done,
            check_every=check_every,
        ),
        now_list=now_list,
        remove_stream=RemoveStream(
            streamer=torrserver,
            library=library,
            messenger=messenger,
            media_server=jellyfin,
            queue=queue,
            clock=clock,
        ),
        remove_download=RemoveDownload(
            downloads=qbittorrent,
            folder=downloads_folder,
            messenger=messenger,
            media_server=jellyfin,
            queue=queue,
            clock=clock,
            viewing=unit_of_work,
        ),
        refresh_libraries=RefreshLibraries(media_server=jellyfin),
        auto_remux=auto_remux,
        one_version=one_version,
        scan_waitlist=ScanWaitlist(
            uow=unit_of_work, queue=queue, clock=clock, settings=settings_desk
        ),
        check_waiting=WaitSearch(
            uow=unit_of_work,
            searches=unit_of_work,
            search=run_search,
            clock=clock,
            ids=UuidGenerator(),
        ),
        auto_done=auto_done,
        deliver_wait=DeliverWait(
            uow=unit_of_work,
            searches=unit_of_work,
            messenger=messenger,
            ids=UuidGenerator(),
            profile=profile,
            space=search_space,
            auto=AutoAdd(
                viewing=unit_of_work,
                downloads=qbittorrent,
                clicks=wait_clicks,
                one_version=one_version,
                library=library,
            ),
        ),
        record_playback=RecordPlayback(uow=unit_of_work, ids=UuidGenerator()),
        fetch_poster=FetchPoster(
            uow=unit_of_work,
            posters=posters,
        ),
        backfill_genres=BackfillGenres(uow=unit_of_work, catalog=catalog, clock=clock),
        work_poster=WorkPoster(uow=unit_of_work),
        poster_dots=SyncPosterDots(
            uow=unit_of_work,
            wall=board_wall,
            playback=JellyfinPlayback(
                base_url=str(settings.jellyfin_url),
                api_key=settings.jellyfin_api_key.get_secret_value(),
            ),
            images=JellyfinImages(
                base_url=str(settings.jellyfin_url),
                api_key=settings.jellyfin_api_key.get_secret_value(),
            ),
            drawer=PillowPosterDot(),
            clock=clock,
        ),
        board_wall=board_wall,
        board_title=board_title,
        board_play=BuildPlay(
            title=board_title,
            playback=JellyfinPlayback(
                base_url=str(settings.jellyfin_url),
                api_key=settings.jellyfin_api_key.get_secret_value(),
            ),
        ),
        title_notes=TitleNotes(uow=unit_of_work, wall=board_wall),
        board_remove=RemoveRelease(
            streamer=torrserver,
            downloads=qbittorrent,
            queue=queue,
            viewing=unit_of_work,
        ),
        board_notices=BoardNotices(uow=unit_of_work, clock=clock),
        notice_actions=NoticeActions(
            uow=unit_of_work,
            clicks=wait_clicks,
            author=BoardAuthor(
                uow=unit_of_work,
                ids=UuidGenerator(),
                bootstrap=settings.bootstrap_users,
            ),
        ),
        follow_series=FollowSeries(uow=unit_of_work, clock=clock),
        catalog_search=SearchCatalog(uow=unit_of_work, catalog=catalog, clock=clock),
        wait_desk=WaitDesk(
            uow=unit_of_work,
            waiting=add_to_waitlist,
            clicks=wait_clicks,
            listing=waitlist,
            posters=posters,
            settings=settings_desk,
            searches=unit_of_work,
            queue=queue,
            clock=clock,
        ),
        torrent_files=TorrentFileDesk(
            uow=unit_of_work,
            catalog=catalog,
            owned=owned,
            downloads=qbittorrent,
            queue=queue,
            clock=clock,
            ids=UuidGenerator(),
            starter=start_torrent_file,
            profile=profile,
        ),
        measure_torrent_file=MeasureTorrentFile(
            uow=unit_of_work,
            streamer=torrserver,
            probe=Ffprobe(),
            clock=clock,
            profile=profile,
            starter=start_torrent_file,
            temporary=temporary_torrents,
            warn=logger.warning,
            speed_seconds=settings.speed_measure_seconds,
        ),
        clean_torrent_file=CleanTorrentFile(
            uow=unit_of_work,
            streamer=torrserver,
            temporary=temporary_torrents,
            warn=logger.warning,
        ),
        stale_question=stale_question,
        scan_series=ScanSeries(
            uow=unit_of_work, queue=queue, clock=clock, settings=settings_desk
        ),
        check_series=CheckSeries(
            uow=unit_of_work,
            queue=queue,
            clock=clock,
            streamer=torrserver,
            library=library,
            stream_base=stream_base,
            media_server=jellyfin,
            messenger=messenger,
            settings=settings_desk,
            catalog=catalog,
            probe=Ffprobe(),
            downloads=qbittorrent,
            temporary=temporary_torrents,
        ),
        collect_metrics=CollectMetrics(
            system_metrics(),
            settings.version,
            ServiceSources(
                database=PostgresMetricsDatabase(engine, profile),
                dependencies=_dependencies(settings),
                torrents=HttpActiveTorrents(
                    base_url=str(settings.torrserver_url).rstrip("/")
                ),
                downloads=qbittorrent
                if settings.qbit_password.get_secret_value()
                else None,
                storage=(
                    DownloadsDisk(path=settings.downloads_dir)
                    if settings.downloads_dir
                    else None
                ),
            ),
            clock,
        ),
    )


def _dependencies(settings: Settings) -> tuple[DependencyProbe, ...]:
    """Апки, про які `/metrics` каже «відповідає»: без ключа чи пароля апку не налаштовано — рядка про неї нема."""
    wanted = (
        ("torrserver", str(settings.torrserver_url), "echo", True),
        (
            "jellyfin",
            str(settings.jellyfin_url),
            "health",
            bool(settings.jellyfin_api_key.get_secret_value()),
        ),
        (
            "qbittorrent",
            str(settings.qbit_url),
            "",
            bool(settings.qbit_password.get_secret_value()),
        ),
        (
            "prowlarr",
            str(settings.prowlarr_url),
            "ping",
            bool(settings.prowlarr_api_key.get_secret_value()),
        ),
    )
    return tuple(
        HttpDependency(app=app, url=url.rstrip("/") + "/" + path)
        for app, url, path, configured in wanted
        if configured
    )


def _channel_of(settings: Settings) -> Channel | None:
    return None if settings.chat() is None else Channel.TELEGRAM


def _service_probes(settings: Settings) -> dict[str, ServiceProbe | None]:
    """Проби сервісів для кабінету; без ключа чи пароля сервіс не налаштовано — проби нема."""
    jellyfin_key = settings.jellyfin_api_key.get_secret_value()
    prowlarr_key = settings.prowlarr_api_key.get_secret_value()
    qbit_password = settings.qbit_password.get_secret_value()
    return {
        "jellyfin": HttpServiceProbe(
            app="jellyfin",
            url=str(settings.jellyfin_url),
            path="/System/Info",
            headers={"X-Emby-Token": jellyfin_key},
        )
        if jellyfin_key
        else None,
        "torrserver": HttpServiceProbe(
            app="torrserver", url=str(settings.torrserver_url), path="/echo"
        ),
        "prowlarr": HttpServiceProbe(
            app="prowlarr",
            url=str(settings.prowlarr_url),
            path="/api/v1/system/status",
            headers={"X-Api-Key": prowlarr_key},
        )
        if prowlarr_key
        else None,
        "qbittorrent": HttpServiceProbe(
            app="qbittorrent",
            url=str(settings.qbit_url),
            login=(settings.qbit_user, qbit_password),
        )
        if qbit_password
        else None,
    }


def _telegram_directory(settings: Settings) -> TelegramBotIdentity | None:
    """Назви групи й бота для кабінету; без каналу їх нема."""
    chat = settings.chat()
    if chat is None:
        return None
    return TelegramBotIdentity(
        token=chat.bot_token.get_secret_value(), chat_id=chat.chat_id
    )


def build_messenger(
    settings: Settings, unit_of_work: UnitOfWorkFactory, clock: Clock
) -> Messenger | None:
    """Адаптер свого бота; `None` — каналу нема."""
    chat = settings.chat()
    if chat is None:
        return None
    return TelegramMessenger(
        token=chat.bot_token.get_secret_value(),
        chat_id=chat.chat_id,
        unit_of_work=unit_of_work,
        clock=clock,
        sleep=asyncio.sleep,
    )


def build_title_pick(
    catalog: TitleCatalog,
    unit_of_work: UnitOfWorkFactory,
    messenger: Messenger,
    queue: JobQueue,
    clock: Clock,
) -> TitlePick:
    """Вибір тайтла в чаті: список із каталогу, а пошук — після натискання."""
    return TitlePick(
        catalog=SearchCatalog(uow=unit_of_work, catalog=catalog, clock=clock),
        messenger=messenger,
        clock=clock,
        ids=UuidGenerator(),
        start=StartSearch(
            messenger=messenger,
            queue=queue,
            ids=UuidGenerator(),
            clock=clock,
            titles=TitleLookup(catalog=catalog),
        ),
    )


def build_find_question(
    messenger: Messenger | None,
    unit_of_work: UnitOfWorkFactory,
    queue: JobQueue,
    clock: Clock,
) -> FindQuestion:
    return FindQuestion(
        uow=unit_of_work,
        questioner=_returning_questioner(messenger, queue, clock),
        clock=clock,
    )


class _NoChat:
    """Без каналу чату питати нема в кого: обробники повідомлень тоді ніхто й не викликає."""

    async def ask(self, message: OutgoingMessage, *, reply_to: str | None) -> str:
        raise MessengerUnavailable("каналу чату нема")


def _questioner(messenger: Messenger | None) -> Questioner:
    """Питати вміє лише свій бот Telegram."""
    return messenger if isinstance(messenger, TelegramMessenger) else _NoChat()


def _returning_questioner(
    messenger: Messenger | None, queue: JobQueue, clock: Clock
) -> Questioner:
    """Запитання, після якого кнопки під полем вводу повернуться й без відповіді."""
    return ReturningQuestioner(
        questioner=_questioner(messenger), queue=queue, clock=clock
    )
