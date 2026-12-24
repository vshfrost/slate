"""Нотатка до перегляду: «📝» → відповідь на запитання бота.

Нотатка належить тайтлу (`application/board/note.py`) і спільна з бордою; пише будь-хто, хто має доступ до чату.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from application.board.note import NotesWorld, PlayedNotes
from application.ports.clock import Clock
from application.ports.messenger import Messenger, Questioner
from application.ports.played import WatchedUnitOfWork
from application.ports.questions import QuestionsUnitOfWork
from application.watched import replies
from domain.identity.ids import UserId


class NotesUnitOfWork(WatchedUnitOfWork, QuestionsUnitOfWork, NotesWorld, Protocol):
    pass


@dataclass(frozen=True, kw_only=True)
class WatchedNotes:
    uow: Callable[[], NotesUnitOfWork]
    messenger: Messenger
    clock: Clock
    titles: PlayedNotes
    questioner: Questioner

    async def ask(self, user_id: UserId, view_id: UUID) -> None:
        async with self.uow() as tx:
            found = await tx.played.get(view_id)
        if found is None:
            await self.messenger.send(replies.message(replies.GONE))
            return
        question_id = await self.questioner.ask(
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

    async def write(self, view_id: UUID, note: str) -> None:
        async with self.uow() as tx:
            found = await tx.played.get(view_id)
            if found is not None:
                await self.titles.write(tx, found, note)
            await tx.commit()
        text = replies.GONE if found is None else replies.noted(replies.name(found))
        await self.messenger.send(replies.message(text))
