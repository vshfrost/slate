"""Перевірка ключа TMDB запитом до API."""

import http.client
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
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
        """Ключ у адресі запиту, тому ні адреса, ні текст винятку не потрапляють у помилку."""
        query = urllib.parse.urlencode({"api_key": key})
        request = urllib.request.Request(f"{self._base_url}/authentication?{query}")  # noqa: S310 — https
        try:
            with self._urlopen(request, timeout=self._timeout):
                return True
        except urllib.error.HTTPError as error:
            with error:
                if error.code == HTTPStatus.UNAUTHORIZED:
                    return False
                reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        raise SetupError(
            f"TMDB недоступний ({reason}). Перевір інтернет на сервері й повтори: slate setup tmdb"
        )
