"""TorrServer: налаштування й перевірка через його HTTP API."""

from collections.abc import Callable
from typing import Any


class TorrServerWebApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] | None = None,
        attempts: int = 10,
        pause: float = 1.0,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        raise NotImplementedError

    def settings(self, url: str) -> dict[str, Any]:
        raise NotImplementedError

    def apply(self, url: str, settings: dict[str, Any]) -> None:
        raise NotImplementedError

    def torrents(self, url: str) -> int:
        raise NotImplementedError
