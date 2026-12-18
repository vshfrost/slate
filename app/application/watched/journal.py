"""`/log`: журнал додавань (стрім чи скачування) сторінками по 20."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import tzinfo
from zoneinfo import ZoneInfo

from application.ports.messenger import (
    Button,
    MessageEdit,
    Messenger,
    SentMessage,
)
from application.ports.viewing import JournalEntry, ViewingUnitOfWork
from application.watched import replies
from domain.identity.access import Action

EMPTY = "Ще нічого не додавали."
STREAM = "▶️ стрім"
DOWNLOAD = "⬇️ скачування"
_TITLE, _WHO, _QUALITY = 55, 16, 30


@dataclass(frozen=True, slots=True)
class Page:
    number: int
    entries: Sequence[JournalEntry]
    more: bool  # є старіші

    @property
    def first(self) -> int:
        return (self.number - 1) * replies.PAGE_SIZE + 1


def listing(page: Page, zone: tzinfo) -> str:
    lines: list[str] = []
    for number, entry in enumerate(page.entries, page.first):
        when = entry.watched_at.astimezone(zone).strftime("%d.%m.%Y %H:%M")
        details = [
            when,
            replies.short(entry.who or entry.role, _WHO),
            DOWNLOAD if entry.downloaded else STREAM,
        ]
        if quality := replies.short(entry.quality, _QUALITY):
            details.append(quality)
        lines.append(f"{number}. {replies.short(entry.title, _TITLE)}")
        lines.append("   " + " · ".join(details))
    return "\n".join(lines) or EMPTY


def keyboard(page: Page, message_id: str) -> tuple[tuple[Button, ...], ...]:
    here: Mapping[str, str | int] = {"p": page.number, "m": message_id}
    arrows: list[Button] = []
    if page.number > 1:
        arrows.append(Button("◀️", Action.LOG, {**here, "p": page.number - 1}))
    if page.more:
        arrows.append(Button("▶️", Action.LOG, {**here, "p": page.number + 1}))
    return (tuple(arrows),) if arrows else ()


@dataclass(frozen=True, kw_only=True)
class LogList:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self) -> None:
        """Нове повідомлення. Кнопки несуть його id, тож зʼявляються редагуванням."""
        page = await self._page(1)
        sent = await self.messenger.send(
            replies.message(listing(page, self.zone), replies.LOG_TITLE)
        )
        if buttons := keyboard(page, sent.id):
            await self.messenger.edit(sent, MessageEdit(buttons=buttons))

    async def turn(self, number: int, message_id: str) -> None:
        page = await self._page(number)
        await self.messenger.edit(
            SentMessage(message_id),
            MessageEdit(
                text=listing(page, self.zone), buttons=keyboard(page, message_id)
            ),
        )

    async def _page(self, number: int) -> Page:
        size = replies.PAGE_SIZE
        async with self.uow() as tx:
            found = await tx.viewing.journal(limit=size + 1, offset=(number - 1) * size)
        return Page(number, found[:size], len(found) > size)
