"""Порт веб-інтерфейсу Prowlarr для борди: вхід і проксі запитів браузера. Не плутати з пошуком (`ports/search.py`)."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Protocol


class ProwlarrWebUnavailable(Exception):
    """Prowlarr не відповів (служба стоїть чи мережі нема)."""


class ProwlarrLoginRefused(Exception):
    """Prowlarr не прийняв логін і пароль slate."""


def _nothing() -> None:
    return None


@dataclass(slots=True)
class WebResponse:
    status: int
    headers: list[tuple[str, str]]
    body: Iterator[bytes]
    # Закриває з'єднання з Prowlarr; браузер міг піти, не дочитавши відповідь.
    close: Callable[[], None] = field(default=_nothing)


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
