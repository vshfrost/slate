"""Порт сховища подій борди: усе, що slate сказав у канали, і що з цього вже дійшло до зовнішнього каналу."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.messenger import (
    Button,
    CardBlock,
    EventDetails,
    MessageEdit,
    NoticeKind,
    Subject,
)
from application.ports.unit_of_work import UnitOfWork
from domain.identity.channel import Channel
from domain.identity.ids import UserId


@dataclass(frozen=True, slots=True, kw_only=True)
class BoardEvent:
    id: UUID
    created_at: datetime
    title: str
    text: str
    image: str | None = None
    buttons: tuple[tuple[Button, ...], ...] = ()
    mention: UserId | None = None
    keyboard_button: str | None = None
    subject: Subject | None = None
    card: tuple[CardBlock, ...] | None = None
    version: int = 1  # зростає з кожною правкою
    notice: NoticeKind | None = None  # `None` — у дзвіночок не потрапляє
    read_at: datetime | None = None  # коли дзвіночок відкрили; `None` — нове
    # Чим закрито питання сповіщення (з якого каналу); `None` — ще відкрите.
    resolved: str | None = None
    details: EventDetails | None = None  # серії події; `None` — не про серії


@dataclass(frozen=True, slots=True)
class Delivery:
    """Що дійшло до зовнішнього каналу: id його повідомлення й версія події, яку він має."""

    event_id: UUID
    channel: Channel
    sent_id: str | None  # None — канал ще нічого не отримав
    version: int  # 0 — нічого


class BoardRepository(Protocol):
    async def add(self, event: BoardEvent, *, channels: Sequence[Channel]) -> None:
        """Подія й по записові доставки на кожен зовнішній канал."""
        ...

    async def get(self, event_id: UUID) -> BoardEvent | None: ...

    async def edit(self, event_id: UUID, change: MessageEdit) -> BoardEvent | None:
        """Застосовує правку, піднімає версію; `None` — події нема."""
        ...

    async def recent(self, *, limit: int) -> list[BoardEvent]:
        """Найновіші першими."""
        ...

    async def notices(self, *, since: datetime, limit: int) -> list[BoardEvent]:
        """Сповіщення не старші за `since`, найновіші першими."""
        ...

    async def unread_notices(self, *, since: datetime) -> int: ...

    async def read_notices(self, *, now: datetime) -> None:
        """Усе непрочитане стає прочитаним: прочитане спільне для всіх."""
        ...

    async def resolve(self, event_id: UUID, resolution: str) -> bool:
        """Закриває питання події; `False` — його вже закрито (чи події нема): виграє один."""
        ...

    async def reopen(self, event_id: UUID) -> None:
        """Знімає закриття, коли дія не вдалася."""
        ...

    async def drop_notice(self, event_id: UUID) -> bool:
        """Подія лишається в чаті, але з дзвіночка зникає; `False` — такого сповіщення нема."""
        ...

    async def delivery(
        self, event_id: UUID, channel: Channel, *, for_update: bool = False
    ) -> Delivery | None:
        """`for_update` — тримає запис до кінця транзакції: канал не отримає подію двічі."""
        ...

    async def mark_delivered(
        self, event_id: UUID, channel: Channel, *, sent_id: str, version: int
    ) -> None: ...


class BoardUnitOfWork(UnitOfWork, Protocol):
    @property
    def board(self) -> BoardRepository: ...
