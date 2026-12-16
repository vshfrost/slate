"""Use case-и історії переглянутого для складання чату в BDD."""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.messenger import Messenger
from application.watched.clicks import WatchedClicks
from application.watched.log import LogView
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from infrastructure.db.unit_of_work import UnitOfWorkFactory


@dataclass(frozen=True)
class Watched:
    listing: WatchedList
    notes: WatchedNotes
    log: LogView
    clicks: WatchedClicks


def watched(
    uow: UnitOfWorkFactory, messenger: Messenger, clock: Clock, ids: IdGenerator
) -> Watched:
    listing = WatchedList(uow=uow, messenger=messenger, zone=ZoneInfo("Europe/Kyiv"))
    notes = WatchedNotes(uow=uow, messenger=messenger, clock=clock)
    return Watched(
        listing=listing,
        notes=notes,
        log=LogView(uow=uow, messenger=messenger, clock=clock, ids=ids),
        clicks=WatchedClicks(listing=listing, notes=notes),
    )
