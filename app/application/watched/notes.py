"""Нотатка до перегляду: «📝» → відповідь на запитання бота (`telegram`)
чи наступне повідомлення тієї ж людини (notificator: питати він не вміє).

Пише лише той, хто додав роздачу (`played.added_by`); роль перевіряє use case чату.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol
from uuid import UUID

from application.board.note import PlayedNotes
from application.ports.clock import Clock
from application.ports.messenger import Messenger, Questioner
from application.ports.played import Played, WatchedUnitOfWork
from application.ports.questions import QuestionsUnitOfWork
from application.watched import replies
from domain.identity.ids import UserId

WAIT_FOR = timedelta(minutes=10)  # забуте «📝» не зʼїсть пошук через день


class NotesUnitOfWork(WatchedUnitOfWork, QuestionsUnitOfWork, Protocol):
    pass


@dataclass(frozen=True, kw_only=True)
class WatchedNotes:
    uow: Callable[[], NotesUnitOfWork]
    messenger: Messenger
    clock: Clock
    titles: PlayedNotes | None = None
    questioner: Questioner | None = None

    async def ask(self, user_id: UserId, view_id: UUID) -> None:
        async with self.uow() as tx:
            found = await tx.played.get(view_id)
            allowed = found is not None and found.added_by == user_id
            if self.questioner is None:
                if allowed:
                    await tx.viewing.await_note(user_id, view_id, self.clock.now())
                else:
                    # Текст після відмови не має лягти в запис, обраний раніше.
                    await tx.viewing.take_awaited_note(user_id)
                await tx.commit()
        if found is None:
            text = replies.GONE
        elif not allowed:
            text = replies.NOT_AUTHOR
        elif self.questioner is not None:
            await self._question(self.questioner, user_id, found)
            return
        else:
            minutes = int(WAIT_FOR.total_seconds() // 60)
            text = replies.ask_note(replies.name(found), minutes)
        await self.messenger.send(replies.message(text))

    async def _question(
        self, questioner: Questioner, user_id: UserId, found: Played
    ) -> None:
        question_id = await questioner.ask(
            replies.note_question(replies.name(found), user_id), reply_to=None
        )
        async with self.uow() as tx:
            await tx.questions.add(
                question_id, user_id, self.clock.now(), view_id=found.id
            )
            await tx.commit()

    async def claim_reply(self, question_id: str, user_id: UserId) -> UUID | None:
        """Запис, якщо це відповідь людини на своє запитання про нотатку."""
        async with self.uow() as tx:
            view_id = await tx.questions.claim_note(question_id, user_id)
            await tx.commit()
        return view_id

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
