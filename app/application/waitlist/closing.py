"""Закриття питання сповіщення листа очікування: відповідь в одному каналі закриває дію в іншому.

Питання — подія борди (`board_events`) з кнопками. Той, хто відповів першим, закриває її (`claim`); рівно один виграє, тож
подвійне й одночасне натискання виконує дію один раз. Закрита подія показує, що вирішено, на борді й у Telegram.
"""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.chat.broadcast import EVENT_PREFIX
from application.ports.board import BoardUnitOfWork
from application.ports.messenger import MessageEdit, Messenger, SentMessage

MARK = "✅"


@dataclass(frozen=True, kw_only=True)
class Closing:
    uow: Callable[[], BoardUnitOfWork]
    messenger: Messenger

    async def claim(self, event_id: UUID, line: str) -> str | None:
        """`None` — питання закрито цим викликом (чи події нема): дію можна виконувати; інакше — чим його вже закрито."""
        async with self.uow() as tx:
            if await tx.board.resolve(event_id, line):
                await tx.commit()
                return None
            event = await tx.board.get(event_id)
        return None if event is None else event.resolved

    async def release(self, event_id: UUID) -> None:
        """Дія не вдалася: питання знову відкрите."""
        async with self.uow() as tx:
            await tx.board.reopen(event_id)
            await tx.commit()

    async def announce(self, event_id: UUID, line: str) -> None:
        """Текст події показує, чим її закрито; Telegram отримує правку, коли відповідає."""
        async with self.uow() as tx:
            event = await tx.board.get(event_id)
        if event is None:
            return
        await self.messenger.edit(
            SentMessage(EVENT_PREFIX + event_id.hex),
            MessageEdit(text=f"{event.text}\n\n{MARK} {line}"),
        )
