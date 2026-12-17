"""`/series` для складання чату в BDD."""

from zoneinfo import ZoneInfo

from application.ports.messenger import Messenger
from application.series.show import SeriesList
from infrastructure.db.unit_of_work import UnitOfWorkFactory


def series_list(uow: UnitOfWorkFactory, messenger: Messenger) -> SeriesList:
    return SeriesList(uow=uow, messenger=messenger, zone=ZoneInfo("Europe/Kyiv"))
