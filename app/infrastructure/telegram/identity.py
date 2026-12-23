"""Назви групи й бота для кабінету: `getMe` і `getChat`. Токен стоїть в адресі, тож у помилки він не потрапляє."""

import json
from typing import Any

from application.ports.account import TelegramIdentity, TelegramUnavailable
from application.ports.messenger import MessengerUnavailable
from infrastructure.telegram.api import request

TIMEOUT_SECONDS = 5.0
ANSWER_LIMIT = 65536
_OK = 200


class TelegramBotIdentity:
    def __init__(self, *, token: str, chat_id: str) -> None:
        self._token = token
        self._chat_id = chat_id

    async def identity(self) -> TelegramIdentity:
        bot = await self._result("getMe", {})
        group = await self._result("getChat", {"chat_id": self._chat_id})
        title, username = group.get("title"), bot.get("username")
        if not isinstance(title, str) or not isinstance(username, str):
            raise TelegramUnavailable("Telegram віддав не всі назви")
        name = bot.get("first_name")
        return TelegramIdentity(
            group=title,
            bot_name=name if isinstance(name, str) else username,
            bot_username=username,
        )

    async def _result(self, method: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            status, answer = await request(
                self._token,
                method,
                json.dumps(body).encode(),
                wait_seconds=TIMEOUT_SECONDS,
                limit=ANSWER_LIMIT,
            )
        except MessengerUnavailable:
            raise TelegramUnavailable("Telegram недоступний") from None
        result = answer.get("result")
        if status != _OK or not answer.get("ok") or not isinstance(result, dict):
            raise TelegramUnavailable(f"Telegram відмовив у {method}")
        return result
