"""Адаптер Messenger на notificator: POST /v1/notify і PATCH /v1/messages/{id}.

Повідомлення йде в чат бота notificator (його задає `bot`; без нього — типовий). Токен клієнта й текст
повідомлень у помилки та лог не потрапляють.
"""

import asyncio
import json
import logging
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from application.ports.messenger import (
    Button,
    MessageEdit,
    MessengerUnavailable,
    OutgoingMessage,
    SentMessage,
)
from application.ports.users import IdentityUnitOfWork
from domain.identity.ids import UserId

logger = logging.getLogger(__name__)

type Keyboard = tuple[tuple[Button, ...], ...]

TIMEOUT_SECONDS = 10.0


class NotificatorMessenger:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        callback_url: str,
        users: Callable[[], IdentityUnitOfWork] | None = None,
        bot: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._callback_url = callback_url
        self._users = users
        self._bot = bot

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
        if message.mention is not None:
            mention = await self._mention(message.mention)
            if mention is not None:
                body["mention"] = mention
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

    async def _mention(self, user_id: UserId) -> dict[str, Any] | None:
        """`None` — тегнути нема як: без id Telegram чи імені notificator відмовить."""
        if self._users is None:
            return None
        async with self._users() as tx:
            identity = await tx.users.chat_identity(user_id)
        if identity is None:
            return None
        chat_user_id, name = identity
        if not chat_user_id.value.isdecimal() or not name.strip():
            return None
        return {"id": int(chat_user_id.value), "name": name}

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
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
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
