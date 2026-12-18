"""TorrServer: налаштування й перевірка через його HTTP API."""

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from application.ports.setup import ServiceUnavailable

_TIMEOUT = 10.0
_BODY_LIMIT = 20 * 1024 * 1024


class TorrServerWebApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        attempts: int = 10,
        pause: float = 1.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._urlopen = urlopen
        self._attempts = attempts
        self._pause = pause
        self._sleep = sleep

    def settings(self, url: str) -> dict[str, Any]:
        answer = self._post(url, "/settings", {"action": "get"})
        if not isinstance(answer, dict):
            raise ServiceUnavailable("TorrServer віддав налаштування не об'єктом")
        return answer

    def apply(self, url: str, settings: dict[str, Any]) -> None:
        self._post(url, "/settings", {"action": "set", "sets": settings})

    def torrents(self, url: str) -> int:
        answer = self._post(url, "/torrents", {"action": "list"})
        if answer is None:
            return 0
        if not isinstance(answer, list):
            raise ServiceUnavailable("TorrServer відповів не списком торентів")
        return len(answer)

    def _post(self, url: str, path: str, body: dict[str, Any]) -> Any:
        """Лише помилки з'єднання повторюються: сервіс міг щойно стартувати."""
        base = url.rstrip("/")
        for attempt in range(self._attempts):
            request = urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                base + path,
                data=json.dumps(body).encode(),
                headers={"Content-Type": "application/json"},
            )
            try:
                with self._urlopen(request, timeout=_TIMEOUT) as response:
                    payload = response.read(_BODY_LIMIT)
            except urllib.error.HTTPError as error:
                with error:
                    code = error.code
                raise ServiceUnavailable(
                    f"TorrServer відхилив налаштування чи запит (HTTP {code}) {path}"
                ) from None
            except OSError, http.client.HTTPException:
                if attempt + 1 < self._attempts:
                    self._sleep(self._pause)
                continue
            try:
                return json.loads(payload) if payload.strip() else None
            except ValueError:
                raise ServiceUnavailable("TorrServer відповів не JSON") from None
        raise ServiceUnavailable(
            f"TorrServer не відповідає за адресою {base}. Перевір: systemctl status torrserver"
        )
