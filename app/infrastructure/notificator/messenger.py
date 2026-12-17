"""Адаптер Messenger на notificator: POST /v1/notify і PATCH /v1/messages/{id}.

Повідомлення йде в чат бота notificator (його задає `bot`; без нього — типовий). Токен клієнта й текст
повідомлень у помилки та лог не потрапляють.
"""

import asyncio
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from application.ports.messenger import (
    Button,
    MessageEdit,
    MessengerUnavailable,
    OutgoingMessage,
    SentMessage,
)

logger = logging.getLogger(__name__)

type Keyboard = tuple[tuple[Button, ...], ...]


class NotificatorMessenger:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        callback_url: str,
        bot: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._callback_url = callback_url
        self._bot = bot
        self._timeout = timeout

    async def send(self, message: OutgoingMessage) -> SentMessage:
        body: dict[str, Any] = {
            "title": message.title,
            "text": message.text,
            "severity": "info",
            "status": "firing",
            "plain": True,  # звичайне повідомлення чату, не алерт: без маркера 🔴/✅
        }
        if self._bot is not None:
            body["bot"] = self._bot
        if message.image is not None:
            body["image"] = message.image
        self._add_buttons(body, message.buttons)
        answer = await self._call("POST", "/v1/notify", body)
        sent_id = answer.get("id")
        if not isinstance(sent_id, str) or not sent_id:
            raise MessengerUnavailable("notificator не повернув id повідомлення")
        return SentMessage(id=sent_id)

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        body: dict[str, Any] = {}
        if change.title is not None:
            body["title"] = change.title
        if change.text is not None:
            body["text"] = change.text
        if change.image is not None:
            body["image"] = change.image
        if change.buttons is not None:
            self._add_buttons(body, change.buttons)
        if not body:
            return
        await self._call("PATCH", f"/v1/messages/{sent.id}", body)

    def _add_buttons(self, body: dict[str, Any], buttons: Keyboard) -> None:
        if not buttons:
            return
        body["buttons"] = [
            [
                {"text": b.text, "data": {"action": b.action.value, **b.args}}
                for b in row
            ]
            for row in buttons
        ]
        body["callback"] = self._callback_url

    async def _call(
        self, method: str, path: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._call_blocking, method, path, body)

    def _call_blocking(
        self, method: str, path: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        request = urllib.request.Request(  # noqa: S310 (адреса з налаштувань: лише http/https)
            self._base_url + path,
            # Кирилиця як \uXXXX не вміщує сторінку в ліміт тіла notificator (16 КБ).
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            method=method,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._token}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
                payload = response.read(65536)
        except urllib.error.HTTPError as error:
            logger.warning("notificator %s %s: HTTP %d", method, path[:16], error.code)
            raise MessengerUnavailable(
                f"notificator відповів HTTP {error.code}"
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            logger.warning("notificator недоступний: %s", type(error).__name__)
            raise MessengerUnavailable("notificator недоступний") from None
        try:
            parsed = json.loads(payload)
        except ValueError:
            raise MessengerUnavailable("notificator відповів не JSON") from None
        return parsed if isinstance(parsed, dict) else {}
