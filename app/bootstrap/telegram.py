"""Процес вхідних повідомлень власного бота. Запуск: `python -m bootstrap.telegram`."""

from collections.abc import Awaitable, Callable

from bootstrap.container import Container
from infrastructure.telegram.updates import TelegramUpdates


def build_updates(
    container: Container, *, sleep: Callable[[float], Awaitable[None]]
) -> TelegramUpdates:
    raise NotImplementedError


def main() -> None:
    raise NotImplementedError
