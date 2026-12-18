"""Процес вхідних повідомлень власного бота. Запуск: `python -m bootstrap.telegram`."""

import asyncio
import logging
import signal
from collections.abc import Awaitable, Callable

from bootstrap.container import Container, build_container
from bootstrap.settings import Settings, TelegramChat
from infrastructure.telegram.updates import TelegramUpdates


def build_updates(
    container: Container, *, sleep: Callable[[float], Awaitable[None]]
) -> TelegramUpdates:
    chat = container.settings.chat()
    if not isinstance(chat, TelegramChat):
        raise TypeError("getUpdates читає лише канал telegram")
    return TelegramUpdates(
        token=chat.bot_token.get_secret_value(),
        chat_id=chat.chat_id,
        unit_of_work=container.unit_of_work,
        clock=container.clock,
        handle_message=container.handle_chat_message,
        handle_click=container.handle_chat_click,
        sleep=sleep,
    )


async def _serve(container: Container) -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for number in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(number, stop.set)
    try:
        await build_updates(container, sleep=asyncio.sleep).run(stop)
    finally:
        await container.engine.dispose()


def main() -> None:
    settings = Settings()
    if not isinstance(settings.chat(), TelegramChat):
        raise SystemExit("bootstrap.telegram працює лише з SLATE_CHAT_CHANNEL=telegram")
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s"
    )
    asyncio.run(_serve(build_container(settings)))


if __name__ == "__main__":
    main()
