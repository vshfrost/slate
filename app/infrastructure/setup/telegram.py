"""Telegram Bot API для майстра: `getMe`, пошук групи за командою в ній і кнопка в цій групі.

Токен стоїть в адресі запиту, тому ні адреса, ні текст винятків не потрапляють у помилки.
"""

import http.client
import json
import math
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from application.ports.setup import BotInfo, GroupMessage
from application.setup.wizard import SetupError
from infrastructure.telegram.keyboard import reply_keyboard

API_URL = "https://api.telegram.org"
POLL_SECONDS = 25  # довжина одного довгого опиту getUpdates
HTTP_MARGIN = 10.0  # запас на мережу понад довгий опит
ANSWER_LIMIT = 1024 * 1024
GROUP_TYPES = ("group", "supergroup")


class BotApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._urlopen = urlopen
        self._monotonic = monotonic
        # Слідом за останнім побаченим оновленням; `None` — ще не слухали (старе пропустимо).
        self._offset: int | None = None

    def get_me(self, token: str) -> BotInfo | None:
        status, answer = self._call(token, "getMe", {}, 10.0)
        if status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.NOT_FOUND):
            return None
        self._expect_ok(status, "getMe")
        me = answer.get("result")
        if not isinstance(me, dict):
            raise SetupError("Telegram відповів без даних бота")
        return BotInfo(username=str(me.get("username") or ""))

    def show_button(self, token: str, chat_id: str, text: str, button: str) -> None:
        body = {"chat_id": chat_id, "text": text, **reply_keyboard(button)}
        status, _ = self._call(token, "sendMessage", body, 10.0)
        self._expect_ok(status, "sendMessage")

    def wait_for_group_command(
        self, token: str, wait_seconds: float, on_text: Callable[[], None]
    ) -> GroupMessage | None:
        if self._offset is None:
            self._drain(token)
        deadline = self._monotonic() + wait_seconds
        while (remaining := deadline - self._monotonic()) > 0:
            poll = min(remaining, POLL_SECONDS)
            for update in self._updates(token, math.ceil(poll)):
                if (found := _group_message(update)) is None:
                    continue
                message, text = found
                if text.startswith("/"):
                    return message
                if text:
                    on_text()
        return None

    def _drain(self, token: str) -> None:
        self._updates(token, 0)

    def _updates(self, token: str, wait: int) -> list[dict[str, Any]]:
        body: dict[str, Any] = {"timeout": wait, "allowed_updates": ["message"]}
        if self._offset is not None:
            body["offset"] = self._offset
        status, answer = self._call(token, "getUpdates", body, wait + HTTP_MARGIN)
        if status == HTTPStatus.CONFLICT:
            raise SetupError(
                "У бота задано webhook, тому getUpdates не працює. "
                "Зніми його: https://api.telegram.org/bot<токен>/deleteWebhook — і повтори: slate setup telegram"
            )
        if status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.NOT_FOUND):
            raise SetupError("Telegram більше не приймає токен бота")
        self._expect_ok(status, "getUpdates")
        result = answer.get("result")
        updates = (
            [u for u in result if isinstance(u, dict)]
            if isinstance(result, list)
            else []
        )
        ids = [u["update_id"] for u in updates if isinstance(u.get("update_id"), int)]
        if ids:
            self._offset = max(ids) + 1
        elif self._offset is None:
            self._offset = 0
        return updates

    @staticmethod
    def _expect_ok(status: int, method: str) -> None:
        if status != HTTPStatus.OK:
            raise SetupError(f"Telegram {method}: відповідь HTTP {status}")

    def _call(
        self, token: str, method: str, body: dict[str, Any], timeout: float
    ) -> tuple[int, dict[str, Any]]:
        request = urllib.request.Request(  # noqa: S310 — адреса стала: https
            f"{API_URL}/bot{token}/{method}",
            data=json.dumps(body).encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with self._urlopen(request, timeout=timeout) as response:
                status, payload = int(HTTPStatus.OK), response.read(ANSWER_LIMIT)
        except urllib.error.HTTPError as error:
            with error:
                status, payload = error.code, error.read(ANSWER_LIMIT)
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
            raise SetupError(
                f"Telegram недоступний ({reason}). Перевір інтернет на сервері й повтори крок"
            ) from None
        try:
            answer = json.loads(payload)
        except ValueError:
            answer = {}
        return int(status), answer if isinstance(answer, dict) else {}


def _group_message(update: dict[str, Any]) -> tuple[GroupMessage, str] | None:
    """Повідомлення людини в групі та його текст; у службових і без тексту він порожній."""
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat, sender = message.get("chat"), message.get("from")
    if not isinstance(chat, dict) or chat.get("type") not in GROUP_TYPES:
        return None
    if (
        not isinstance(sender, dict)
        or sender.get("is_bot")
        or not isinstance(sender.get("id"), int)
        or not isinstance(chat.get("id"), int)
    ):
        return None
    name = " ".join(
        str(part)
        for part in (sender.get("first_name"), sender.get("last_name"))
        if part
    )
    return (
        GroupMessage(
            chat_id=str(chat["id"]),
            author_id=str(sender["id"]),
            author_name=name or str(sender.get("username") or sender["id"]),
        ),
        str(message.get("text") or ""),
    )
