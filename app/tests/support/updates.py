"""Оновлення Telegram і процес getUpdates проти фейкового Bot API — для кроків BDD."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from anyio.from_thread import BlockingPortal

from application.ports.messenger import Button, OutgoingMessage
from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from bootstrap.telegram import build_updates
from domain.identity.access import Action
from tests.support.bot_api import FakeBotApi

TOKEN = "123456:bot-token-for-bdd"  # noqa: S105 — тестовий, не секрет
OTHER_TOKEN = "654321:other-token-for-bdd"  # noqa: S105 — тестовий, не секрет
CHAT = -1001234567890
VERSION = "1.2.3-test"
OTHER_CHAT = -1009999999999
# Кнопки під полем вводу: напис — команда, під нею назва. Без `selective`: клавіатуру бачать усі учасники групи.
KEYBOARD = {
    "keyboard": [[{"text": "/find\n🔎 Знайти"}, {"text": "/now\n🍿 Що є"}]],
    "is_persistent": True,
    "resize_keyboard": True,
}


@dataclass
class Bot:
    portal: BlockingPortal
    database_url: str
    api: FakeBotApi
    pauses: list[float] = field(default_factory=list)
    containers: list[Container] = field(default_factory=list)

    def container(self, token: str = TOKEN) -> Container:
        """Новий контейнер — як після перезапуску процесу."""
        container = build_container(
            Settings(
                database_url=self.database_url,
                chat_channel="telegram",
                telegram_bot_token=token,
                telegram_chat_id=str(CHAT),
                version=VERSION,
            )
        )
        self.containers.append(container)
        return container

    def run(self, *, stop_on: str | None = None, token: str = TOKEN) -> None:
        """Процес працює, доки є оновлення (`stop_on` — зупинити на цьому методі Bot API)."""
        container = self.container(token)
        self.api.token = token

        async def sleep(seconds: float) -> None:
            self.pauses.append(seconds)

        async def serve() -> None:
            stop = asyncio.Event()
            loop = asyncio.get_running_loop()

            def halt() -> None:
                loop.call_soon_threadsafe(stop.set)

            self.api.on_idle = halt
            self.api.on_call = lambda method: halt() if method == stop_on else None
            updates = build_updates(container, sleep=sleep)
            await asyncio.wait_for(updates.run(stop), 15)

        self.portal.call(serve)

    def push_button(self, action: Action, **args: str | int) -> str:
        """Повідомлення бота з кнопкою; повертає її callback_data."""
        container = self.container()
        message = OutgoingMessage(
            title="Кнопки",
            text="Кнопки",
            buttons=((Button(text="Далі", action=action, args=args),),),
        )
        before = len(self.api.calls)
        assert container.messenger is not None
        self.portal.call(container.messenger.send, message)
        ((_, body),) = self.api.calls[before:]
        del self.api.calls[before:]
        return str(body["reply_markup"]["inline_keyboard"][0][0]["callback_data"])

    def close(self) -> None:
        for container in self.containers:
            self.portal.call(container.engine.dispose)

    def sent(self) -> list[str]:
        """Тексти надісланих у чат повідомлень."""
        return [body["text"] for body in self.api.bodies("sendMessage")]

    def answers(self) -> list[dict[str, Any]]:
        return self.api.bodies("answerCallbackQuery")


def message(
    update_id: int,
    text: str | None,
    *,
    sender: int = 1001,
    first_name: str = "Оля",
    last_name: str | None = None,
    chat: int = CHAT,
    chat_type: str = "supergroup",
    is_bot: bool = False,
    reply_to: int | None = None,
) -> dict[str, Any]:
    person: dict[str, Any] = {
        "id": sender,
        "is_bot": is_bot,
        "first_name": first_name,
    }
    if last_name:
        person["last_name"] = last_name
    body: dict[str, Any] = {
        "message_id": update_id,
        "from": person,
        "chat": {"id": chat, "type": chat_type},
    }
    if text is None:
        body["new_chat_members"] = [person]
    else:
        body["text"] = text
    if reply_to is not None:
        body["reply_to_message"] = {"message_id": reply_to, "chat": body["chat"]}
    return {"update_id": update_id, "message": body}


def click(
    update_id: int,
    data: str,
    *,
    sender: int = 1001,
    first_name: str = "Оля",
    chat: int = CHAT,
) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"q{update_id}",
            "from": {"id": sender, "is_bot": False, "first_name": first_name},
            "message": {"message_id": 1, "chat": {"id": chat, "type": "supergroup"}},
            "data": data,
        },
    }


def press_button(bot: Bot, sender: int, label: str) -> None:
    """Людина натискає кнопку `label` у своєму останньому повідомленні (з тегом) і процес обробляє натискання."""
    found = [
        button["callback_data"]
        for _, body in bot.api.delivered
        if f"tg://user?id={sender}" in body["text"]
        for row in body.get("reply_markup", {}).get("inline_keyboard", [])
        for button in row
        if button["text"] == label
    ]
    assert found, f"кнопки «{label}» для людини {sender} нема: {bot.sent()}"
    bot.api.updates.append(click(10 + len(bot.api.updates), found[-1], sender=sender))
    bot.run()
