"""Канали для BDD: борда (справжня, в Postgres) і зовнішній канал-фейк, зібрані в `Broadcast`."""

from dataclasses import dataclass
from datetime import timedelta

from anyio.from_thread import BlockingPortal

from application.chat.broadcast import DELIVER_JOB, Broadcast, ChannelDelivery
from application.chat.find_question import FindQuestion
from application.chat.use_cases import HandleChatClick, HandleChatMessage
from application.download.remove import DownloadClicks
from application.jobs.processor import JobProcessor
from application.now.remove import NowClicks
from application.now.show import NowList
from application.ports.board import BoardEvent
from application.ports.clock import Clock
from application.search.clicks import SearchClicks
from application.search.owned import OwnedLookup
from application.search.start import StartSearch
from application.settings.desk import FixedSettings
from application.waitlist.add import AddToWaitlist
from application.waitlist.clicks import WaitClicks
from application.waitlist.show import WaitList
from domain.identity.channel import Channel
from domain.jobs.retry import RetryPolicy
from infrastructure.audit.access_log import LoggingAccessLog
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.clock import FakeClock
from tests.support.ids import SequentialIds
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog
from tests.support.series import series_list
from tests.support.torrents import FakeDownloads, FakeStreamer
from tests.support.watched import watched as watched_parts

RETRY = RetryPolicy(
    max_attempts=5,
    base_delay=timedelta(seconds=30),
    max_delay=timedelta(hours=1),
    abandoned_after=timedelta(minutes=5),
)


@dataclass
class Channels:
    """Борда й, якщо підключено, зовнішній канал (фейк з пам'яттю надісланого)."""

    broadcast: Broadcast
    external: FakeMessenger | None
    delivery: ChannelDelivery | None
    uow: UnitOfWorkFactory
    queue: PostgresJobQueue
    clock: FakeClock

    def worker(self) -> JobProcessor:
        """Воркер, що вміє лише доставляти: решта задач сценарію йому не потрібна."""
        assert self.delivery is not None
        return JobProcessor(
            queue=self.queue,
            handlers={DELIVER_JOB: self.delivery.execute},
            retry=RETRY,
            clock=self.clock,
            worker_id="test",
        )


def connect(
    uow: UnitOfWorkFactory,
    queue: PostgresJobQueue,
    clock: FakeClock,
    *,
    external: FakeMessenger | None,
    channel: Channel = Channel.TELEGRAM,
) -> Channels:
    delivery = (
        None
        if external is None
        else ChannelDelivery(
            uow=uow, messenger=external, channel=channel, queue=queue, clock=clock
        )
    )
    broadcast = Broadcast(
        uow=uow, ids=SequentialIds(start=9000), clock=clock, delivery=delivery
    )
    return Channels(broadcast, external, delivery, uow, queue, clock)


async def board_events(uow: UnitOfWorkFactory, limit: int = 50) -> list[BoardEvent]:
    """Події борди, найновіші першими."""
    async with uow() as tx:
        return await tx.board.recent(limit=limit)


def run_jobs(portal: BlockingPortal, worker: JobProcessor) -> int:
    """Воркер виконує все, що готове зараз; повертає, скільки задач узяв."""
    taken = 0
    while portal.call(worker.run_next):
        taken += 1
        assert taken < 100, "воркер не зупиняється"
    return taken


def chat_handlers(
    uow: UnitOfWorkFactory,
    channels: Channels,
    queue: PostgresJobQueue,
    clock: Clock,
    *,
    channel: Channel | None,
) -> tuple[HandleChatMessage, HandleChatClick]:
    """Обробники чату поверх `Broadcast`, як їх збирає контейнер."""
    messenger = channels.broadcast
    ids = SequentialIds(start=500)
    streamer = FakeStreamer(FakeClock())
    downloads = FakeDownloads()
    waitlist = WaitList(uow=uow, messenger=messenger)
    now_list = NowList(
        streamer=streamer,
        downloads=downloads,
        messenger=messenger,
        queue=queue,
        clock=clock,
    )
    parts = watched_parts(uow, messenger, clock, SequentialIds(start=700))
    message = HandleChatMessage(
        start_search=StartSearch(
            messenger=messenger, queue=queue, ids=SequentialIds(start=800), clock=clock
        ),
        now_list=now_list,
        waitlist=waitlist,
        watched_list=parts.listing,
        watched_notes=parts.notes,
        log_view=parts.log,
        series_list=series_list(uow, messenger),
        find_question=FindQuestion(
            uow=uow, questioner=channels.external or FakeMessenger(), clock=clock
        ),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=ids,
        channel=channel,
    )
    click = HandleChatClick(
        search_clicks=SearchClicks(
            uow=uow,
            messenger=messenger,
            clock=clock,
            queue=queue,
            owned=OwnedLookup(streamer=streamer, downloads=downloads),
            streamer=streamer,
            ids=SequentialIds(start=900),
            waiting=AddToWaitlist(
                uow=uow,
                catalog=FakeCatalog(),
                messenger=messenger,
                clock=clock,
                ids=ids,
                settings=FixedSettings(),
            ),
        ),
        download_clicks=DownloadClicks(
            queue=queue, downloads=downloads, messenger=messenger, clock=clock
        ),
        now_clicks=NowClicks(
            streamer=streamer,
            messenger=messenger,
            queue=queue,
            clock=clock,
            listing=now_list,
        ),
        wait_clicks=WaitClicks(
            uow=uow,
            searches=uow,
            messenger=messenger,
            queue=queue,
            clock=clock,
            ids=ids,
            listing=waitlist,
        ),
        watched_clicks=parts.clicks,
        series_list=series_list(uow, messenger),
        uow=uow,
        messenger=messenger,
        access_log=LoggingAccessLog(),
        version="test",
        ids=ids,
        channel=channel,
    )
    return message, click
