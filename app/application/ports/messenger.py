"""Порт Messenger: застосунок відповідає людям у чаті, не знаючи, який це канал."""

from dataclasses import dataclass
from typing import Protocol

from domain.identity.access import Action


class MessengerUnavailable(Exception):
    """Канал не прийняв повідомлення (недоступний, відмовив, хибна відповідь)."""


@dataclass(frozen=True, slots=True)
class Button:
    """Кнопка під повідомленням; натискання повертається як дія `action`."""

    text: str
    action: Action


@dataclass(frozen=True, slots=True, kw_only=True)
class OutgoingMessage:
    title: str
    text: str
    buttons: tuple[tuple[Button, ...], ...] = ()
    image: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageEdit:
    """Що змінити в надісланому повідомленні; `None` — лишити як було. Кнопки прибрати не можна."""

    title: str | None = None
    text: str | None = None
    image: str | None = None
    buttons: tuple[tuple[Button, ...], ...] | None = None


@dataclass(frozen=True, slots=True)
class SentMessage:
    """Непрозорий ідентифікатор надісланого повідомлення в каналі."""

    id: str


class Messenger(Protocol):
    async def send(self, message: OutgoingMessage) -> SentMessage: ...

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None: ...
