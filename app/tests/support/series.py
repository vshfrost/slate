"""`/series` для складання чату в BDD."""

from zoneinfo import ZoneInfo

from application.ports.clock import Clock
from application.ports.messenger import Messenger
from application.ports.torrents import TorrentStreamer
from application.series.show import SeriesList
from application.series.stale import StaleQuestion
from infrastructure.db.unit_of_work import UnitOfWorkFactory


def series_list(uow: UnitOfWorkFactory, messenger: Messenger) -> SeriesList:
    return SeriesList(uow=uow, messenger=messenger, zone=ZoneInfo("Europe/Kyiv"))


def stale_question(
    uow: UnitOfWorkFactory,
    messenger: Messenger,
    streamer: TorrentStreamer,
    clock: Clock,
) -> StaleQuestion:
    return StaleQuestion(uow=uow, messenger=messenger, streamer=streamer, clock=clock)
