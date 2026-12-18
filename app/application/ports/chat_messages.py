"""Порт сховища надісланих ботом повідомлень: що в них зараз і дані їхніх кнопок."""

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Protocol

from application.ports.unit_of_work import UnitOfWork


class ChatMessageRepository(Protocol):
    async def save(
        self,
        key: str,
        *,
        created_at: datetime,
        state: Mapping[str, Any],
        buttons: Mapping[str, Mapping[str, str | int]],
    ) -> None:
        """Стан замінюється; дані кнопок додаються до збережених раніше."""
        ...

    async def state(self, key: str) -> Mapping[str, Any] | None: ...

    async def button_data(
        self, callback_data: str, *, now: datetime | None = None
    ) -> Mapping[str, str | int] | None:
        """Дані кнопки за коротким ключем, що прийшов з каналу; `None` — не знайдено
        чи, коли задано `now`, повідомлення вже застаріло."""
        ...


class ChatMessagesUnitOfWork(UnitOfWork, Protocol):
    @property
    def chat_messages(self) -> ChatMessageRepository: ...
