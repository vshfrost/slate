"""Збирання use case-ів листа очікування для BDD-сценаріїв чату."""

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.media import TitleCatalog
from application.settings.desk import CurrentSettings, FixedSettings
from application.waitlist.add import AddToWaitlist
from application.waitlist.clicks import WaitClicks
from application.waitlist.show import WaitList
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from infrastructure.jobs.queue import PostgresJobQueue
from tests.support.messenger import FakeMessenger
from tests.support.search import FakeCatalog


def wait_list(uow: UnitOfWorkFactory, messenger: FakeMessenger) -> WaitList:
    return WaitList(uow=uow, messenger=messenger)


def add_to_waitlist(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    clock: Clock,
    ids: IdGenerator,
    catalog: TitleCatalog | None = None,
    settings: CurrentSettings | None = None,
) -> AddToWaitlist:
    return AddToWaitlist(
        uow=uow,
        catalog=FakeCatalog() if catalog is None else catalog,
        messenger=messenger,
        clock=clock,
        ids=ids,
        settings=FixedSettings() if settings is None else settings,
    )


def wait_clicks(
    uow: UnitOfWorkFactory,
    messenger: FakeMessenger,
    queue: PostgresJobQueue,
    clock: Clock,
    ids: IdGenerator,
) -> WaitClicks:
    return WaitClicks(
        uow=uow,
        searches=uow,
        messenger=messenger,
        queue=queue,
        clock=clock,
        ids=ids,
        listing=wait_list(uow, messenger),
    )
