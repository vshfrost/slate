"""`/log`: журнал додавань сторінками по 20."""

from collections.abc import Callable
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from application.ports.messenger import Messenger
from application.ports.viewing import ViewingUnitOfWork


@dataclass(frozen=True, kw_only=True)
class LogList:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self) -> None:
        raise NotImplementedError

    async def turn(self, number: int, message_id: str) -> None:
        raise NotImplementedError
