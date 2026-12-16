"""`/watched`: історія переглянутого сторінками."""

from collections.abc import Callable
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from application.ports.messenger import Messenger
from application.ports.viewing import ViewingUnitOfWork


@dataclass(frozen=True, kw_only=True)
class WatchedList:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self, *, admin: bool) -> None:
        return None
