"""Нотатка до перегляду: «📝» → наступне повідомлення admin. Роль перевіряє use case чату."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from application.ports.clock import Clock
from application.ports.messenger import Messenger
from application.ports.played import WatchedUnitOfWork
from application.watched import replies
from domain.identity.ids import UserId

WAIT_FOR = timedelta(minutes=10)  # забуте «📝» не зʼїсть пошук через день


@dataclass(frozen=True, kw_only=True)
class WatchedNotes:
    uow: Callable[[], WatchedUnitOfWork]
    messenger: Messenger
    clock: Clock

    async def ask(self, user_id: UserId, view_id: UUID) -> None:
        async with self.uow() as tx:
            found = await tx.played.get(view_id)
            if found is not None:
                await tx.viewing.await_note(user_id, view_id, self.clock.now())
                await tx.commit()
        text = (
            replies.GONE
            if found is None
            else replies.ask_note(
                replies.name(found), int(WAIT_FOR.total_seconds() // 60)
            )
        )
        await self.messenger.send(replies.message(text))

    async def claim(self, user_id: UserId) -> UUID | None:
        """Запис, нотатку до якого чекаємо від людини; очікування знімається."""
        async with self.uow() as tx:
            awaited = await tx.viewing.take_awaited_note(user_id)
            await tx.commit()
        if awaited is None or self.clock.now() - awaited[1] >= WAIT_FOR:
            return None
        return awaited[0]

    async def write(self, view_id: UUID, note: str) -> None:
        async with self.uow() as tx:
            found = await tx.played.get(view_id)
            await tx.played.set_note(view_id, note.strip())
            await tx.commit()
        text = replies.GONE if found is None else replies.noted(replies.name(found))
        await self.messenger.send(replies.message(text))
