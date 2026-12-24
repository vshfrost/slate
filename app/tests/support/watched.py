"""Use case-и історії переглянутого для складання чату в BDD."""

from dataclasses import dataclass
from zoneinfo import ZoneInfo

from application.board.note import PlayedNotes
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.messenger import Messenger
from application.watched.clicks import WatchedClicks
from application.watched.journal import LogList
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from infrastructure.db.unit_of_work import UnitOfWorkFactory
from tests.support.messenger import FakeMessenger


@dataclass(frozen=True)
class Watched:
    listing: WatchedList
    notes: WatchedNotes
    log: LogList
    clicks: WatchedClicks


def watched(
    uow: UnitOfWorkFactory, messenger: Messenger, clock: Clock, ids: IdGenerator
) -> Watched:
    titles = PlayedNotes()
    listing = WatchedList(
        uow=uow, messenger=messenger, zone=ZoneInfo("Europe/Kyiv"), titles=titles
    )
    # Запитання про нотатку йдуть у той самий фейк; за `Broadcast` — в окремий.
    notes = WatchedNotes(
        uow=uow,
        messenger=messenger,
        clock=clock,
        titles=titles,
        questioner=messenger
        if isinstance(messenger, FakeMessenger)
        else FakeMessenger(),
    )
    log = LogList(uow=uow, messenger=messenger, zone=ZoneInfo("Europe/Kyiv"))
    return Watched(
        listing=listing,
        notes=notes,
        log=log,
        clicks=WatchedClicks(listing=listing, notes=notes, journal=log),
    )
