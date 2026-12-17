"""Адаптер Messenger на Telegram Bot API (свій бот slate)."""

from collections.abc import Awaitable, Callable
from typing import Protocol

from application.ports.chat_messages import ChatMessagesUnitOfWork
from application.ports.clock import Clock
from application.ports.messenger import MessageEdit, OutgoingMessage, SentMessage
from application.ports.users import IdentityUnitOfWork


class TelegramUnitOfWork(IdentityUnitOfWork, ChatMessagesUnitOfWork, Protocol):
    pass


class TelegramMessenger:
    def __init__(
        self,
        *,
        token: str,
        chat_id: str,
        unit_of_work: Callable[[], TelegramUnitOfWork],
        clock: Clock,
        sleep: Callable[[float], Awaitable[None]],
    ) -> None:
        self._token = token
        self._chat_id = chat_id
        self._unit_of_work = unit_of_work
        self._clock = clock
        self._sleep = sleep

    async def send(self, message: OutgoingMessage) -> SentMessage:
        raise NotImplementedError

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        raise NotImplementedError
