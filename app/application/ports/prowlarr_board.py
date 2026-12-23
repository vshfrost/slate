"""Порт веб-інтерфейсу Prowlarr для борди: вхід і проксі запитів браузера. Не плутати з пошуком (`ports/search.py`)."""

from collections.abc import Callable, Iterator, Sequence
from typing import Protocol


class ProwlarrWebUnavailable(Exception):
    """Prowlarr не відповів (служба стоїть чи мережі нема)."""


class ProwlarrLoginRefused(Exception):
    """Prowlarr не прийняв логін і пароль slate."""


class WebResponse:
    def __init__(
        self,
        status: int,
        headers: list[tuple[str, str]],
        body: Iterator[bytes],
        close: Callable[[], None] | None = None,
    ) -> None:
        self.status = status
        self.headers = headers
        self.body = body
        self.close = close


class ProwlarrWeb(Protocol):
    def login(self, user: str, password: str) -> str:
        """Значення кукі входу Prowlarr (`ProwlarrAuth`)."""
        ...

    def send(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> WebResponse:
        """Один запит до Prowlarr без переходів за `Location`. `target` — шлях із запитом."""
        ...
