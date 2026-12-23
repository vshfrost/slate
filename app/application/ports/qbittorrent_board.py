"""Порт веб-інтерфейсу qBittorrent для борди: вхід і проксі запитів браузера. Не плутати зі скачуваннями (`ports/torrents.py`)."""

from collections.abc import Sequence
from typing import Protocol

from application.ports.prowlarr_board import WebResponse


class QBittorrentWebUnavailable(Exception):
    """qBittorrent не відповів (служба стоїть чи мережі нема)."""


class QBittorrentLoginRefused(Exception):
    """qBittorrent не прийняв логін і пароль slate."""


class QBittorrentWeb(Protocol):
    def login(self, user: str, password: str) -> str:
        """Значення кукі входу qBittorrent (`SID`)."""
        ...

    def send(
        self,
        method: str,
        target: str,
        headers: Sequence[tuple[str, str]],
        body: bytes,
    ) -> WebResponse:
        """Один запит до qBittorrent без переходів за `Location`. `target` — шлях із запитом."""
        ...
