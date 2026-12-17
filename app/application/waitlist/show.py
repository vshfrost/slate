"""`/wait` і «🗑» біля тайтла."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.ports.messenger import Messenger
from application.ports.waitlist import WaitlistUnitOfWork
from application.waitlist import replies


@dataclass(frozen=True, kw_only=True)
class WaitList:
    uow: Callable[[], WaitlistUnitOfWork]
    messenger: Messenger

    async def show(self) -> None:
        async with self.uow() as tx:
            entries = await tx.waitlist.all()
        await self.messenger.send(replies.listing(entries))

    async def remove(self, entry_id: UUID) -> None:
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is not None:
                await tx.waitlist.remove(entry_id)
                await tx.commit()
        await self.messenger.send(
            replies.gone() if entry is None else replies.removed(entry)
        )
