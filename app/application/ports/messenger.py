"""Порт Messenger: застосунок відповідає людям у чаті, не знаючи, який це канал."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol
from uuid import UUID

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
    # Синя кнопка в картці Telegram (`style="primary"`); решта нейтральні. Борда й списки колір не беруть.
    primary: bool = False
    # Назва-посилання в картці Telegram (`style="link"`): без рамки, довгий текст переноситься.
    link: bool = False
    # Опис під назвою в клітинці таблиці Telegram; в інших місцях порожній.
    note: str = ""


class BlockKind(StrEnum):
    HEADING = "heading"  # назва групи (H5)
    TEXT = "text"  # абзац
    BUTTONS = "buttons"  # один ряд кнопок на всю ширину
    TABLE = "table"  # таблиця з рамками на один стовпець: кнопка на клітинку


@dataclass(frozen=True, slots=True)
class CardBlock:
    """Блок картки: заголовок, абзац або ряд кнопок. Картку показує лише Telegram; решта каналів бере `title`, `text` і `buttons`."""

    kind: BlockKind
    text: str = ""
    buttons: tuple[Button, ...] = ()


class SubjectKind(StrEnum):
    SEARCH = "search"  # id пошуку
    RECORD = "record"  # id запису журналу додавань
    TITLE = "title"  # id тайтла на борді
    WAITLIST = "wait"  # лист очікування


@dataclass(frozen=True, slots=True, kw_only=True)
class EventDetails:
    """Що подія пам'ятає про серії: сезон, додані номери, версія й постер; порожнє — не про серії."""

    season: int | None = None
    episodes: tuple[int, ...] = ()
    release: str | None = None  # hash роздачі, яку відкрити
    poster: str | None = None


class NoticeKind(StrEnum):
    """Подія, яку борда показує в дзвіночку; решта подій лишається лише в чаті."""

    DOWNLOADED = "downloaded"  # скачування готове
    FOUND = "found"  # знахідка з листа очікування
    ADDED = "added"  # роздачу з листа додано чи замінено
    EPISODES = "episodes"  # серіал оновився
    REMUX = "remux"  # ремукс завершено, відкладено чи не вдався
    DECIDED = "decided"  # «Виріши за мене»
    ADD_FAILED = "add_failed"  # роздачу не додано
    SEARCH_READY = "search_ready"  # пошук завершився
    DOWNLOAD_FAILED = "download_failed"  # скачування зупинилось: помилка чи зависло
    NO_SPACE = "no_space"  # для кращої версії бракує місця


@dataclass(frozen=True, slots=True)
class Subject:
    """Про що подія: вид і id, за якими борда покаже дані, а не текст чату."""

    kind: SubjectKind
    id: str


@dataclass(frozen=True, slots=True, kw_only=True)
class OutgoingMessage:
    title: str
    text: str
    buttons: tuple[tuple[Button, ...], ...] = ()
    image: str | None = None
    mention: UserId | None = None
    reply_to: str | None = None  # id надісланого повідомлення, на яке це відповідь
    # Не `None` — повідомлення несе кнопки під полем вводу в усіх учасників Telegram (їх завжди дві: пошук
    # і «Що є»); натискання надсилає боту текст кнопки. Під `buttons` їх нема. Telegram не дає редагувати
    # повідомлення з ними: став лише там, де правок не буде.
    keyboard_button: str | None = None
    # Список, питання «Так / Ні» чи підказка: лише в канал, де розмову відкрили, а не в усі.
    local: bool = False
    # Без звуку сповіщення. Подія борди цього не зберігає: лише для повідомлень, що йдуть прямо в канал.
    silent: bool = False
    subject: Subject | None = None
    notice: NoticeKind | None = None  # показати в дзвіночку борди
    details: EventDetails | None = None
    # Стале id події: повтор з тим самим id не створює другої події.
    event_id: UUID | None = None
    # Rich-вигляд для Telegram: `title` стає H3, `image` — постером; `text` і `buttons` лишаються для решти каналів.
    card: tuple[CardBlock, ...] | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageEdit:
    """Що змінити в надісланому повідомленні; `None` — лишити як було. Кнопки прибрати не можна."""

    title: str | None = None
    text: str | None = None
    image: str | None = None
    buttons: tuple[tuple[Button, ...], ...] | None = None
    # Гортання: міняє повідомлення лише в каналі, де натиснули.
    local: bool = False
    notice: NoticeKind | None = (
        None  # правка робить подію сповіщенням (помилка додавання)
    )
    card: tuple[CardBlock, ...] | None = None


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
