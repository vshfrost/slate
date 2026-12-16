"""Composition root: єдине місце, де конкретні реалізації з'єднуються з портами.

Контейнер тримає налаштування й ФАБРИКИ, а не спільні stateful-обʼєкти на кшталт
сесій БД: unit of work створюється заново на кожну операцію.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine

from application.chat.use_cases import HandleChatClick, HandleChatMessage
from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.ports.messenger import Messenger
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.run import RunSearch
from application.search.start import StartSearch
from bootstrap.settings import Settings
from domain.releases.chain_profile import load_chain_config
from domain.viewing.advisor import load_advisor_config
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.clock import SystemClock
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.ids import UuidGenerator
from infrastructure.jobs.queue import PostgresJobQueue
from infrastructure.media.prowlarr import ProwlarrIndex
from infrastructure.media.tmdb import TmdbCatalog
from infrastructure.notificator.messenger import NotificatorMessenger
from infrastructure.torrents.torrserver import NoDownloads, TorrServer

# Стеля ваги одного скачування для поради «не влізе»; реальне вільне місце зʼявиться зі скачуванням (SL-10).
DOWNLOAD_LIMIT_BYTES = 70 * 1024**3


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    # Пул з'єднань — один на застосунок; закривається в lifespan (bootstrap.api).
    engine: AsyncEngine
    unit_of_work: UnitOfWorkFactory
    clock: Clock
    job_queue: JobQueue
    messenger: Messenger
    # Use case-и без власного стану: UoW створюється на кожну операцію.
    handle_chat_message: HandleChatMessage
    handle_chat_click: HandleChatClick
    run_search: RunSearch


def build_container(settings: Settings) -> Container:
    # Engine лінивий: з'єднання відкриваються при першому запиті, не тут.
    engine = create_engine(settings.database_url.get_secret_value())
    unit_of_work = unit_of_work_factory(engine)
    clock = SystemClock()
    messenger = NotificatorMessenger(
        base_url=str(settings.notificator_url),
        token=settings.notificator_token.get_secret_value(),
        callback_url=str(settings.chat_callback_url),
        bot=settings.chat_bot,
    )
    access_log = LoggingAccessLog()
    queue = PostgresJobQueue(engine, clock)
    catalog = TmdbCatalog(
        base_url=str(settings.tmdb_url),
        api_key=settings.tmdb_api_key.get_secret_value(),
        timeout=settings.tmdb_timeout_seconds,
    )
    return Container(
        settings=settings,
        engine=engine,
        unit_of_work=unit_of_work,
        clock=clock,
        job_queue=queue,
        messenger=messenger,
        handle_chat_message=HandleChatMessage(
            start_search=StartSearch(
                catalog=catalog,
                messenger=messenger,
                queue=queue,
                ids=UuidGenerator(),
                clock=clock,
            ),
            uow=unit_of_work,
            messenger=messenger,
            access_log=access_log,
            version=settings.version,
        ),
        handle_chat_click=HandleChatClick(
            search_clicks=SearchClicks(
                uow=unit_of_work,
                messenger=messenger,
                clock=clock,
                queue=queue,
                owned=OwnedLookup(streamer=TorrServer(), downloads=NoDownloads()),
                streamer=TorrServer(),
            ),
            uow=unit_of_work,
            messenger=messenger,
            access_log=access_log,
            version=settings.version,
        ),
        run_search=RunSearch(
            uow=unit_of_work,
            index=ProwlarrIndex(
                base_url=str(settings.prowlarr_url),
                api_key=settings.prowlarr_api_key.get_secret_value(),
                timeout=settings.prowlarr_timeout_seconds,
            ),
            catalog=catalog,
            messenger=messenger,
            clock=clock,
            chain=load_chain_config({}),
            advisor=load_advisor_config({}),
            space_bytes=DOWNLOAD_LIMIT_BYTES,
            queue=queue,
            owned=OwnedLookup(streamer=TorrServer(), downloads=NoDownloads()),
        ),
    )
