"""«⏳ Чекати» під результатом пошуку: тайтл із TMDB лягає в лист."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.media import TitleCatalog
from application.ports.messenger import Messenger
from application.ports.searches import SearchRecord
from application.ports.waitlist import WaitlistUnitOfWork


@dataclass(frozen=True, kw_only=True)
class AddToWaitlist:
    uow: Callable[[], WaitlistUnitOfWork]
    catalog: TitleCatalog
    messenger: Messenger
    clock: Clock
    ids: IdGenerator

    async def execute(self, record: SearchRecord) -> None:
        return None
