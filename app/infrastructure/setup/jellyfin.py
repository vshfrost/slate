"""Jellyfin за API: стартовий майстер, вхід адміна, бібліотеки, ключ API."""

import urllib.request
from collections.abc import Callable
from typing import Any

from application.ports.setup import LibrarySpec


class JellyfinApi:
    def __init__(
        self,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        timeout: float = 10.0,
    ) -> None:
        self._urlopen = urlopen
        self._timeout = timeout

    def startup_completed(self, url: str) -> bool:
        raise NotImplementedError

    def complete_startup(
        self, url: str, *, language: str, country: str, admin: str, password: str
    ) -> None:
        raise NotImplementedError

    def sign_in(self, url: str, admin: str, password: str) -> str | None:
        raise NotImplementedError

    def library_names(self, url: str, token: str) -> set[str]:
        raise NotImplementedError

    def add_library(self, url: str, token: str, library: LibrarySpec) -> None:
        raise NotImplementedError

    def api_key(self, url: str, token: str, app: str) -> str:
        raise NotImplementedError
