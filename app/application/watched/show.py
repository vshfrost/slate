"""`/watched`: історія переглянутого сторінками по 20."""

from collections.abc import Callable
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.viewing import ViewingUnitOfWork
from application.watched import replies


@dataclass(frozen=True, kw_only=True)
class WatchedList:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self, *, admin: bool) -> None:
        """Нове повідомлення. Кнопки несуть його id, тож зʼявляються редагуванням."""
        page = await self._page(1)
        text = replies.listing(page, self.zone)
        sent = await self.messenger.send(replies.message(text))
        if buttons := replies.keyboard(page, sent.id, admin=admin):
            await self.messenger.edit(sent, MessageEdit(buttons=buttons))

    async def turn(
        self, number: int, message_id: str, *, admin: bool, group: int | None = None
    ) -> None:
        """Гортає (чи відкриває десятку номерів нотаток) у тому самому повідомленні."""
        page = await self._page(number)
        await self.messenger.edit(
            SentMessage(message_id),
            MessageEdit(
                text=replies.listing(page, self.zone),
                buttons=replies.keyboard(page, message_id, admin=admin, group=group),
            ),
        )

    async def _page(self, number: int) -> replies.Page:
        size = replies.PAGE_SIZE
        async with self.uow() as tx:
            found = await tx.viewing.recent(limit=size + 1, offset=(number - 1) * size)
        return replies.Page(number, found[:size], len(found) > size)
