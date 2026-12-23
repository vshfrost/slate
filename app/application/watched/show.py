"""`/watched`: історія переглянутого сторінками по 20."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol
from zoneinfo import ZoneInfo

from application.board.note import NotesWorld, PlayedNotes
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.played import WatchedUnitOfWork
from application.watched import replies


class ListUnitOfWork(WatchedUnitOfWork, NotesWorld, Protocol):
    """Історія переглянутого з нотатками тайтлів."""


@dataclass(frozen=True, kw_only=True)
class WatchedList:
    uow: Callable[[], ListUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo
    titles: PlayedNotes | None = None

    async def show(self) -> None:
        """Нове повідомлення. Кнопки несуть його id, тож зʼявляються редагуванням."""
        page = await self._page(1)
        text = replies.listing(page, self.zone)
        sent = await self.messenger.send(replies.message(text, local=True))
        if buttons := replies.keyboard(page, sent.id):
            await self.messenger.edit(sent, MessageEdit(buttons=buttons))

    async def turn(
        self, number: int, message_id: str, *, group: int | None = None
    ) -> None:
        """Гортає (чи відкриває десятку номерів нотаток) у тому самому повідомленні."""
        page = await self._page(number)
        await self.messenger.edit(
            SentMessage(message_id),
            MessageEdit(
                text=replies.listing(page, self.zone),
                buttons=replies.keyboard(page, message_id, group=group),
            ),
        )

    async def _page(self, number: int) -> replies.Page:
        size = replies.PAGE_SIZE
        async with self.uow() as tx:
            found = await tx.played.recent(limit=size + 1, offset=(number - 1) * size)
            found = await self.titles.overlay(tx, found)
        return replies.Page(number, found[:size], len(found) > size)
