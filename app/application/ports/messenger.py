"""Порт Messenger: застосунок відповідає людям у чаті, не знаючи, який це канал."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol

from domain.identity.access import Action
from domain.identity.ids import UserId


class MessengerUnavailable(Exception):
    """Канал не прийняв повідомлення (недоступний, відмовив, хибна відповідь)."""


@dataclass(frozen=True, slots=True)
class Button:
    """Кнопка під повідомленням; натискання повертається як дія `action`."""

    text: str
    action: Action
    # Додаткові дані кнопки (який пошук, яка сторінка), повертаються разом з `action`.
    args: Mapping[str, str | int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class OutgoingMessage:
    title: str
    text: str
    buttons: tuple[tuple[Button, ...], ...] = ()
    image: str | None = None
    mention: UserId | None = None
    # Кнопка під полем вводу в усіх учасників; натискання надсилає боту її текст. Канал без такої
    # клавіатури (notificator) поле ігнорує, під `buttons` її теж нема. Telegram не дає редагувати
    # повідомлення з нею: став лише там, де правок не буде.
    keyboard_button: str | None = None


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


class Questioner(Protocol):
    """Канал, що вміє спитати людину й упізнати її відповідь."""

    async def ask(self, message: OutgoingMessage, *, reply_to: str | None) -> str:
        """Запитання з полем відповіді лише для `message.mention`; `reply_to` — повідомлення цієї людини.

        Повертає id, на який пошлеться відповідь.
        """
        ...
