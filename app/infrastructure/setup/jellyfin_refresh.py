"""Jellyfin: просить перечитати бібліотеки (`POST /Library/Refresh`) після зміни адреси стрімів."""

import urllib.request
from collections.abc import Callable
from typing import Any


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
        raise NotImplementedError
