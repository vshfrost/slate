"""Jellyfin: просить перечитати бібліотеки (`POST /Library/Refresh`) після зміни адреси стрімів."""

import http.client
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

from application.ports.setup import ServiceUnavailable


class JellyfinLibraryRefresh:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        timeout: float = 10.0,
    ) -> None:
        self._urlopen = urlopen
        self._timeout = timeout

    def refresh(self, url: str, key: str) -> None:
        request = urllib.request.Request(  # noqa: S310 — адреса з налаштувань
            f"{url.rstrip('/')}/Library/Refresh",
            data=b"",
            method="POST",
            headers={"Authorization": f'MediaBrowser Token="{key}"'},
        )
        try:
            with self._urlopen(request, timeout=self._timeout):
                return
        except urllib.error.HTTPError as error:
            reason = f"HTTP {error.code}"
        except (OSError, http.client.HTTPException) as error:
            reason = type(error).__name__
        # Ключ лише в заголовку: ні адреса, ні текст помилки його не містять.
        raise ServiceUnavailable(f"Jellyfin не відповів ({reason})")
