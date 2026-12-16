"""`/log <назва>`: ручний запис перегляду."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.messenger import Messenger
from application.ports.viewing import ViewingUnitOfWork
from domain.identity.ids import UserId


@dataclass(frozen=True, kw_only=True)
class LogView:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    clock: Clock
    ids: IdGenerator

    async def execute(self, user_id: UserId, title: str) -> None:
        return None
