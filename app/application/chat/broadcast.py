"""Розсилка в усі канали: борда є завжди, зовнішній канал (Telegram) — другий.

`Broadcast` — реалізація порту `Messenger`: застосунок, як і раніше, шле в один Messenger.

- Кожна подія спершу зберігається для борди (`board_events`) — це й доставка в борду.
- Зовнішній канал отримує її одразу; не відповів — доставка йде задачею черги з наростальною паузою
  (`DELIVER_JOB`), доки канал не повернеться або не мине `GIVE_UP`.
- Правка міняє збережену подію й доходить до зовнішнього каналу так само. Канал, що ще не отримав подію,
  отримає її вже виправленою.
- `local` (списки, гортання, «Так / Ні», підказки) — лише в канал, де розмову відкрили (`origin.current`).
  Відкрита в зовнішньому каналі, така відповідь іде прямо в нього й на борді не лишається.
- Рівно раз: рядок доставки блокується на час відправки, а `sent_id` записується в тій самій транзакції.
  Процес, що впав між відповіддю каналу й записом, повторить відправку (канали не мають ключа ідемпотентності).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import UUID

from application.chat.origin import current
from application.ports.board import BoardEvent, BoardUnitOfWork
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobAbandoned, JobQueue, JsonValue
from application.ports.messenger import (
    Button,
    MessageEdit,
    Messenger,
    MessengerUnavailable,
    OutgoingMessage,
    SentMessage,
    SubjectKind,
)
from domain.identity.channel import Channel

DELIVER_JOB = "channel_deliver"
EVENT_PREFIX = "evt-"  # id повідомлення від Broadcast; усе інше — id, що дав сам канал
EVENT_ARG = "e"  # дані кнопок листа очікування: з якої події (сповіщення) кнопка; за нею дію закривають в обох каналах
RETRY_BASE = timedelta(seconds=30)
RETRY_MAX = timedelta(hours=1)
GIVE_UP = timedelta(hours=24)  # довше канал не чекаємо: подія лишається на борді


@dataclass(frozen=True, kw_only=True)
class ChannelDelivery:
    """Доставка подій у зовнішній канал: одразу при відправці, а коли канал мовчить — задачею черги."""

    uow: Callable[[], BoardUnitOfWork]
    messenger: Messenger
    channel: Channel
    queue: JobQueue
    clock: Clock
    retry_base: timedelta = RETRY_BASE

    async def deliver(self, event_id: UUID) -> None:
        """Одразу; канал недоступний — подію доставить задача."""
        if not await self.attempt(event_id):
            await self._postpone(event_id, 1)

    async def attempt(self, event_id: UUID) -> bool:
        """`False` — канал недоступний, подія чекає."""
        async with self.uow() as tx:
            delivery = await tx.board.delivery(event_id, self.channel, for_update=True)
            event = await tx.board.get(event_id)
            if delivery is None or event is None:
                return True  # подія не для цього каналу
            try:
                if delivery.sent_id is None:
                    sent_id = (await self.messenger.send(_outgoing(event))).id
                elif delivery.version < event.version:
                    sent_id = delivery.sent_id
                    await self.messenger.edit(SentMessage(sent_id), _edit(event))
                else:
                    return True  # уже доставлено: повтор нічого не шле
            except MessengerUnavailable:
                return False
            await tx.board.mark_delivered(
                event_id, self.channel, sent_id=sent_id, version=event.version
            )
            await tx.commit()
        return True

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        event_id = UUID(hex=str(payload["event_id"]))
        if await self.attempt(event_id):
            return
        async with self.uow() as tx:
            event = await tx.board.get(event_id)
        if event is None:
            return
        if self.clock.now() - event.created_at >= GIVE_UP:
            raise JobAbandoned(f"канал {self.channel.value} мовчить понад добу")
        await self._postpone(event_id, int(str(payload.get("attempt", 1))) + 1)

    async def edit_copy(self, event_id: UUID, change: MessageEdit) -> None:
        """Правка лише копії в зовнішньому каналі (гортання); копії ще нема — нічого."""
        async with self.uow() as tx:
            delivery = await tx.board.delivery(event_id, self.channel)
        if delivery is not None and delivery.sent_id is not None:
            await self.messenger.edit(SentMessage(delivery.sent_id), change)

    async def _postpone(self, event_id: UUID, attempt: int) -> None:
        async with self.uow() as tx:
            event = await tx.board.get(event_id)
        if event is None:
            return
        delay = min(self.retry_base * 2 ** (attempt - 1), RETRY_MAX)
        await self.queue.enqueue(
            DELIVER_JOB,
            {
                "event_id": event_id.hex,
                "channel": self.channel.value,
                "attempt": attempt,
            },
            unique_key=(
                f"{DELIVER_JOB}:{event_id.hex}:{self.channel.value}"
                f":{event.version}:{attempt}"
            ),
            run_at=self.clock.now() + delay,
        )


@dataclass(frozen=True, kw_only=True)
class Broadcast:
    uow: Callable[[], BoardUnitOfWork]
    ids: IdGenerator
    clock: Clock
    delivery: ChannelDelivery | None = None  # `None` — підключено лише борду

    async def send(self, message: OutgoingMessage) -> SentMessage:
        origin = current()
        if self.delivery is not None and message.local and _external(origin):
            # Відкрите в зовнішньому каналі лишається в ньому: на борді його нема.
            return await self.delivery.messenger.send(message)
        if origin is Channel.BOARD and message.mention is not None:
            # За бордою міг бути хтось інший: нікого не тегаємо.
            message = _without_mention(message)
        only_board = message.local and origin is Channel.BOARD
        channels = (
            [self.delivery.channel]
            if self.delivery is not None and not only_board
            else []
        )
        event_id = message.event_id or self.ids.new()
        event = BoardEvent(
            id=event_id,
            created_at=self.clock.now(),
            title=message.title,
            text=message.text,
            image=message.image,
            buttons=_tagged(message, event_id),
            mention=message.mention,
            keyboard_button=message.keyboard_button,
            card=message.card,
            subject=message.subject,
            notice=message.notice,
            details=message.details,
        )
        async with self.uow() as tx:
            # Стале id: повтор після збою бачить подію й не додає другої.
            if message.event_id is None or await tx.board.get(event_id) is None:
                await tx.board.add(event, channels=channels)
                await tx.commit()
        if channels and self.delivery is not None:
            await self.delivery.deliver(event.id)
        return SentMessage(EVENT_PREFIX + event.id.hex)

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        event_id = _event_id(sent.id)
        if event_id is None:
            # Повідомлення, яке дав сам канал (прямий список чи надіслане ще до розсилки).
            if self.delivery is not None:
                await self.delivery.messenger.edit(sent, change)
            return
        origin = current()
        if change.local and origin is not None:
            if self.delivery is not None and _external(origin):
                await self.delivery.edit_copy(event_id, change)
            return  # на борді гортає сама борда
        async with self.uow() as tx:
            event = await tx.board.edit(event_id, change)
            await tx.commit()
        if event is not None and self.delivery is not None:
            await self.delivery.deliver(event.id)


def _tagged(message: OutgoingMessage, event_id: UUID) -> tuple[tuple[Button, ...], ...]:
    """Кнопки листа очікування знають свою подію: відповідь в одному каналі закриває дію в іншому."""
    if message.subject is None or message.subject.kind is not SubjectKind.WAITLIST:
        return message.buttons
    return tuple(
        tuple(
            replace(button, args={**button.args, EVENT_ARG: event_id.hex})
            for button in row
        )
        for row in message.buttons
    )


def _external(origin: Channel | None) -> bool:
    return origin is not None and origin is not Channel.BOARD


def _event_id(sent_id: str) -> UUID | None:
    if not sent_id.startswith(EVENT_PREFIX):
        return None
    try:
        return UUID(hex=sent_id.removeprefix(EVENT_PREFIX))
    except ValueError:
        return None


def _outgoing(event: BoardEvent) -> OutgoingMessage:
    return OutgoingMessage(
        title=event.title,
        text=event.text,
        buttons=event.buttons,
        image=event.image,
        mention=event.mention,
        keyboard_button=event.keyboard_button,
        subject=event.subject,
        card=event.card,
    )


def _edit(event: BoardEvent) -> MessageEdit:
    return MessageEdit(
        title=event.title,
        text=event.text,
        image=event.image,
        buttons=event.buttons or None,
        card=event.card,
    )


def _without_mention(message: OutgoingMessage) -> OutgoingMessage:
    return replace(message, mention=None)
