"""Плагіни Jellyfin за API: каталог, встановлення, перезапуск, налаштування."""

import time
import urllib.request
from collections.abc import Callable
from typing import Any


class JellyfinPluginsApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        attempts: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._urlopen = urlopen
        self._attempts = attempts
        self._sleep = sleep

    def plugin_id(self, url: str, key: str, name: str) -> str | None:
        raise NotImplementedError

    def install(self, url: str, key: str, name: str) -> None:
        raise NotImplementedError

    def restart(self, url: str, key: str) -> None:
        raise NotImplementedError

    def configuration(self, url: str, key: str, plugin_id: str) -> dict[str, Any]:
        raise NotImplementedError

    def set_configuration(
        self, url: str, key: str, plugin_id: str, configuration: dict[str, Any]
    ) -> None:
        raise NotImplementedError
