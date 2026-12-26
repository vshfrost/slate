"""Фейковий Telegram Bot API для BDD: замість `urllib.request.urlopen`, мережі нема."""

import io
import json
import urllib.error
import urllib.request
from collections import defaultdict
from collections.abc import Callable
from email.message import Message
from typing import Any

Answer = tuple[int, dict[str, Any]] | Exception


class FakeBotApi:
    def __init__(self, token: str) -> None:
        self.token = token
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._queued: defaultdict[str, list[Answer]] = defaultdict(list)
        self._message_id = 0
        # Прийняті повідомлення бота: (message_id, тіло запиту).
        self.delivered: list[tuple[int, dict[str, Any]]] = []
        # Черга оновлень для getUpdates; `on_idle` — коли віддавати вже нічого.
        self.updates: list[dict[str, Any]] = []
        self.on_idle: Callable[[], None] = lambda: None
        self.on_call: Callable[[str], None] = lambda method: None
        # Видалені з чату повідомлення: відповідь на них Telegram приймає лише з allow_sending_without_reply.
        self.deleted: set[int] = set()

    def answer(self, method: str, *answers: Answer) -> None:
        """Наступні відповіді методу; `*` — будь-якого. Далі знову успіх."""
        self._queued[method].extend(answers)

    def _deliver(self, body: dict[str, Any]) -> None:
        self._message_id += 1
        self.delivered.append((self._message_id, body))

    def bodies(self, method: str) -> list[dict[str, Any]]:
        return [body for name, body in self.calls if name == method]

    def urlopen(
        self, request: urllib.request.Request, timeout: float | None = None
    ) -> io.BytesIO:
        prefix = f"https://api.telegram.org/bot{self.token}/"
        assert request.full_url.startswith(prefix), "не та адреса Bot API"
        method = request.full_url.removeprefix(prefix)
        assert isinstance(request.data, bytes)
        body = json.loads(request.data)
        self.calls.append((method, body))
        self.on_call(method)
        queued = self._queued[method] or self._queued["*"]
        if queued:
            answer = queued.pop(0)
            if isinstance(answer, Exception):
                raise answer
            status, payload = answer
        elif method == "getUpdates":
            offset = body.get("offset")
            pending = [
                u for u in self.updates if offset is None or u["update_id"] >= offset
            ]
            if not pending:
                self.on_idle()
            status, payload = 200, {"ok": True, "result": pending}
        elif method == "getMe":
            status, payload = 200, {"ok": True, "result": {"username": "slate_bot"}}
        elif method in ("answerCallbackQuery", "setMyCommands"):
            status, payload = 200, {"ok": True, "result": True}
        elif (reply := body.get("reply_parameters")) and reply[
            "message_id"
        ] in self.deleted:
            if reply.get("allow_sending_without_reply") is True:
                self._deliver(
                    {k: v for k, v in body.items() if k != "reply_parameters"}
                )
                status, payload = (
                    200,
                    {"ok": True, "result": {"message_id": self._message_id}},
                )
            else:
                status, payload = (
                    400,
                    {
                        "ok": False,
                        "error_code": 400,
                        "description": "Bad Request: message to be replied not found",
                    },
                )
        else:
            self._deliver(body)
            status, payload = (
                200,
                {"ok": True, "result": {"message_id": self._message_id}},
            )
        stream = io.BytesIO(json.dumps(payload).encode("utf-8"))
        if status >= 400:
            raise urllib.error.HTTPError(
                request.full_url, status, "error", Message(), stream
            )
        return stream


def refusal(status: int, description: str, **extra: Any) -> Answer:
    return status, {
        "ok": False,
        "error_code": status,
        "description": description,
        **extra,
    }
