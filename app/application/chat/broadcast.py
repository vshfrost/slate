"""Розсилка в усі канали: борда є завжди, зовнішній канал (Telegram чи notificator) — другий.

`Broadcast` — реалізація порту `Messenger`: застосунок, як і раніше, шле в один Messenger.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from application.ports.board import BoardUnitOfWork
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.messenger import (
    MessageEdit,
    Messenger,
    OutgoingMessage,
    SentMessage,
)
from domain.identity.channel import Channel

DELIVER_JOB = "channel_deliver"


@dataclass(frozen=True, kw_only=True)
class ChannelDelivery:
    """Доставка подій у зовнішній канал: одразу при відправці, а коли канал мовчить — задачею черги."""

    uow: Callable[[], BoardUnitOfWork]
    messenger: Messenger
    channel: Channel
    queue: JobQueue
    clock: Clock

    async def attempt(self, event_id: UUID) -> bool:
        """`False` — канал недоступний, подія чекає."""
        raise NotImplementedError

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class Broadcast:
    uow: Callable[[], BoardUnitOfWork]
    ids: IdGenerator
    clock: Clock
    delivery: ChannelDelivery | None = None  # `None` — підключено лише борду

    async def send(self, message: OutgoingMessage) -> SentMessage:
        raise NotImplementedError

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        raise NotImplementedError
