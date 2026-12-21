"""Нотатка до перегляду: «📝» → наступне повідомлення тієї ж людини.

Пише лише той, хто додав роздачу (`played.added_by`); роль перевіряє use case чату.
"""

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
            if found is not None and found.added_by == user_id:
                await tx.viewing.await_note(user_id, view_id, self.clock.now())
            else:
                # Текст після відмови не має лягти в запис, обраний раніше.
                await tx.viewing.take_awaited_note(user_id)
            await tx.commit()
        if found is None:
            text = replies.GONE
        elif found.added_by != user_id:
            text = replies.NOT_AUTHOR
        else:
            minutes = int(WAIT_FOR.total_seconds() // 60)
            text = replies.ask_note(replies.name(found), minutes)
        await self.messenger.send(replies.message(text))

    async def claim(self, user_id: UserId) -> UUID | None:
        """Запис, нотатку до якого чекаємо від людини; очікування знімається."""
        async with self.uow() as tx:
            awaited = await tx.viewing.take_awaited_note(user_id)
            await tx.commit()
        if awaited is None or self.clock.now() - awaited[1] >= WAIT_FOR:
            return None
        return awaited[0]

    async def write(self, user_id: UserId, view_id: UUID, note: str) -> None:
        async with self.uow() as tx:
            found = await tx.played.get(view_id)
            written = await tx.played.set_note(view_id, note.strip(), author=user_id)
            await tx.commit()
        if found is None:
            text = replies.GONE
        elif not written:
            text = replies.NOT_AUTHOR
        else:
            text = replies.noted(replies.name(found))
        await self.messenger.send(replies.message(text))
