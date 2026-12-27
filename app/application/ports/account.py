"""Порт кабінету: назви групи й бота Telegram."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


@dataclass(frozen=True, slots=True)
class TelegramIdentity:
    group: str
    bot_name: str
    bot_username: str


class TelegramUnavailable(Exception):
    """Telegram не відповів чи віддав не те, що очікували."""


class TelegramDirectory(Protocol):
    async def identity(self) -> TelegramIdentity:
        """Назва групи й ім'я бота. Не відповів → `TelegramUnavailable`."""
        ...


class Reach(StrEnum):
    OK = "ok"
    DOWN = "down"  # не відповів
    LOGIN = "login"  # відповів, але ключ чи пароль не прийнято


class ServiceProbe(Protocol):
    async def reach(self) -> Reach:
        """Чи відповідає сервіс. Не кидає: збій проби — `Reach.DOWN`."""
        ...
