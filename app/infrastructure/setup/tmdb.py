"""Перевірка ключа TMDB запитом до API."""

import urllib.request
from collections.abc import Callable
from typing import Any

from application.setup.wizard import SetupError


class TmdbKeyCheck:
    def __init__(
        self,
        *,
        base_url: str = "https://api.themoviedb.org/3",
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        timeout: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._urlopen = urlopen
        self._timeout = timeout

    def is_valid(self, key: str) -> bool:
        raise SetupError("не реалізовано")
