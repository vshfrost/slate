"""Фейк Telegram Bot API для майстра `slate setup`: ні мережі, ні справжнього часу."""

import io
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import Message
from typing import Any

from tests.support.bot_api import FakeBotApi


@dataclass
class Arrival:
    at: float
    updates: list[dict[str, Any]]


@dataclass
class FakeTelegram:
    """Bot API одного бота з годинником: довгий опит `getUpdates` проминає час, а не чекає."""

    token: str
    sees_group_messages: bool = True
    username: str = "slate_home_bot"
    webhook: bool = False
    # Чи читає оновлення ще хтось (служба slate-telegram): тоді `getUpdates` відповідає 409.
    other_reader: Callable[[], bool] = lambda: False
    now: float = 0.0
    arrivals: list[Arrival] = field(default_factory=list)
    api: FakeBotApi = field(init=False)
    asked_tokens: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.api = FakeBotApi(self.token)

    def monotonic(self) -> float:
        return self.now

    def _deliver(self, until: float) -> None:
        due = [arrival for arrival in self.arrivals if arrival.at <= until]
        for arrival in due:
            self.arrivals.remove(arrival)
            self.now = max(self.now, arrival.at)
            self.api.updates.extend(arrival.updates)

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        token = request.full_url.split("/bot", 1)[1].split("/", 1)[0]
        method = request.full_url.rsplit("/", 1)[1]
        self.asked_tokens.append(token)
        if token != self.token:
            raise self._refused(request, 401, "Unauthorized")
        if method == "getMe":
            self.api.calls.append((method, {}))
            return self._answer(
                {
                    "id": 1,
                    "is_bot": True,
                    "username": self.username,
                    "can_read_all_group_messages": self.sees_group_messages,
                }
            )
        if method == "getUpdates":
            assert isinstance(request.data, bytes)
            body = json.loads(request.data)
            wait = float(body.get("timeout", 0))
            if self.other_reader():
                raise self._refused(
                    request, 409, "Conflict: terminated by other getUpdates request"
                )
            if self.webhook:
                raise self._refused(
                    request,
                    409,
                    "Conflict: can't use getUpdates while webhook is active",
                )
            self._deliver(self.now)
            offset = body.get("offset")
            if wait and not [
                u
                for u in self.api.updates
                if offset is None or u["update_id"] >= offset
            ]:
                self._deliver(self.now + wait)
                if not any(
                    offset is None or u["update_id"] >= offset for u in self.api.updates
                ):
                    self.now += wait
        return self.api.urlopen(request, timeout)

    @staticmethod
    def _answer(result: dict[str, Any]) -> io.BytesIO:
        return io.BytesIO(json.dumps({"ok": True, "result": result}).encode())

    @staticmethod
    def _refused(
        request: urllib.request.Request, status: int, description: str
    ) -> urllib.error.HTTPError:
        body = json.dumps(
            {"ok": False, "error_code": status, "description": description}
        ).encode()
        return urllib.error.HTTPError(
            request.full_url, status, description, Message(), io.BytesIO(body)
        )


def group_message(
    update_id: int,
    *,
    chat_id: int,
    author_id: int,
    first_name: str,
    chat_type: str = "supergroup",
    is_bot: bool = False,
    text: str = "/version@slate_home_bot",
) -> dict[str, Any]:
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "date": 1,
            "chat": {"id": chat_id, "type": chat_type},
            "from": {"id": author_id, "is_bot": is_bot, "first_name": first_name},
            "text": text,
        },
    }


def bot_added(
    update_id: int, *, chat_id: int, author_id: int, first_name: str
) -> dict[str, Any]:
    """Службове повідомлення «людина додала бота в групу»: тексту в нього нема."""
    update = group_message(
        update_id, chat_id=chat_id, author_id=author_id, first_name=first_name
    )
    del update["message"]["text"]
    update["message"]["new_chat_members"] = [{"id": 1, "is_bot": True}]
    return update
