"""qBittorrent: профіль на диску й systemd, веб-API для перевірки входу."""

from collections.abc import Callable
from typing import Any


class LocalQBittorrentProfile:
    def __init__(
        self,
        conf_path: str = "/var/lib/qbittorrent/qBittorrent/config/qBittorrent.conf",
        *,
        systemctl: Callable[[list[str]], str] | None = None,
        owner: str | None = "qbittorrent",
    ) -> None:
        raise NotImplementedError

    def read_conf(self) -> str | None:
        raise NotImplementedError

    def is_running(self) -> bool:
        raise NotImplementedError

    def stop(self) -> None:
        raise NotImplementedError

    def write_conf(self, text: str) -> None:
        raise NotImplementedError

    def start(self) -> None:
        raise NotImplementedError


class QBittorrentWebApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] | None = None,
        attempts: int = 10,
        pause: float = 1.0,
        sleep: Callable[[float], None] | None = None,
    ) -> None:
        raise NotImplementedError

    def torrents(self, url: str, user: str, password: str) -> int:
        raise NotImplementedError
