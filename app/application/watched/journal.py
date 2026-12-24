"""`/log`: журнал додавань (стрім чи скачування) сторінками по 20."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import tzinfo
from uuid import UUID
from zoneinfo import ZoneInfo

from application.ports.messenger import (
    Button,
    MessageEdit,
    Messenger,
    SentMessage,
)
from application.ports.viewing import JournalEntry, ViewingUnitOfWork
from application.watched import card, replies
from domain.identity.access import Action

EMPTY = "Ще нічого не додавали."
STREAM = "▶️ стрім"
DOWNLOAD = "⬇️ скачування"
BACK = "↩️ Назад"
_TITLE, _WHO, _QUALITY = 55, 16, 30
# Ліміт клавіатури: до 5 рядків по 3 кнопки; під номерами лишаємо рядок гортання.
_DIRECT, _GROUP, _PER_ROW = 12, 10, 3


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


def _rows(buttons: list[Button]) -> tuple[tuple[Button, ...], ...]:
    return tuple(
        tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
    )


def keyboard(
    page: Page, message_id: str, *, group: int | None = None
) -> tuple[tuple[Button, ...], ...]:
    """Номери записів; понад 12 на сторінці — спершу десятки, `group` відкриває одну."""
    here: Mapping[str, str | int] = {"p": page.number, "m": message_id}
    numbers = [
        Button(str(number), Action.LOG, {"v": entry.id.hex, **here})
        for number, entry in enumerate(page.entries, page.first)
    ]
    if len(numbers) <= _DIRECT:
        rows = _rows(numbers)
    elif group is not None:
        chosen = numbers[group * _GROUP : (group + 1) * _GROUP]
        return (*_rows(chosen), (Button("↩️", Action.LOG, here),))
    else:
        rows = _rows(
            [
                Button(
                    f"🔎 {page.first + start}–{page.first + min(start + _GROUP, len(numbers)) - 1}",
                    Action.LOG,
                    {"g": start // _GROUP, **here},
                )
                for start in range(0, len(numbers), _GROUP)
            ]
        )
    arrows: list[Button] = []
    if page.number > 1:
        arrows.append(Button("◀️", Action.LOG, {**here, "p": page.number - 1}))
    if page.more:
        arrows.append(Button("▶️", Action.LOG, {**here, "p": page.number + 1}))
    return (*rows, tuple(arrows)) if arrows else rows


@dataclass(frozen=True, kw_only=True)
class LogList:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self) -> None:
        """Нове повідомлення. Кнопки несуть його id, тож зʼявляються редагуванням."""
        page = await self._page(1)
        sent = await self.messenger.send(
            replies.message(listing(page, self.zone), replies.LOG_TITLE, local=True)
        )
        if buttons := keyboard(page, sent.id):
            await self.messenger.edit(sent, MessageEdit(buttons=buttons))

    async def turn(
        self, number: int, message_id: str, *, group: int | None = None
    ) -> None:
        page = await self._page(number)
        await self.messenger.edit(
            SentMessage(message_id),
            MessageEdit(
                text=listing(page, self.zone),
                buttons=keyboard(page, message_id, group=group),
            ),
        )

    async def open(self, view_id: UUID, number: int, message_id: str) -> None:
        """Картка запису на місці списку; «Назад» веде на сторінку `number`."""
        async with self.uow() as tx:
            found = await tx.viewing.journal_card(view_id)
        back = Button(BACK, Action.LOG, {"p": number, "m": message_id})
        await self.messenger.edit(
            SentMessage(message_id),
            MessageEdit(
                text=replies.GONE if found is None else card.render(found, self.zone),
                buttons=((back,),),
            ),
        )

    async def _page(self, number: int) -> Page:
        size = replies.PAGE_SIZE
        async with self.uow() as tx:
            found = await tx.viewing.journal(limit=size + 1, offset=(number - 1) * size)
        return Page(number, found[:size], len(found) > size)
