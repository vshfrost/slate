"""`/wait` і «🗑» біля тайтла."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.ports.messenger import Messenger
from application.ports.waitlist import WaitlistUnitOfWork


@dataclass(frozen=True, kw_only=True)
class WaitList:
    uow: Callable[[], WaitlistUnitOfWork]
    messenger: Messenger

    async def show(self) -> None:
        return None

    async def remove(self, entry_id: UUID) -> None:
        return None
