"""Prowlarr для майстра: ключ із config.xml і API v1 (проксі FlareSolverr, індексатори)."""

import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from application.ports.setup import IndexerOffer, ProwlarrServer

DEFAULT_CONFIG = Path("/var/lib/prowlarr/config.xml")


class ProwlarrSetup:
    def __init__(
        self,
        config_path: Path = DEFAULT_CONFIG,
        *,
        urlopen: Callable[..., Any] = urllib.request.urlopen,
        timeout: float = 10.0,
    ) -> None:
        self._config_path = config_path
        self._urlopen = urlopen
        self._timeout = timeout

    def read_api_key(self) -> str:
        raise NotImplementedError

    def connect(self, base_url: str, api_key: str) -> ProwlarrServer:
        raise NotImplementedError


class _Unused:
    def ensure_flaresolverr(self, url: str) -> int:
        raise NotImplementedError

    def public_indexers(self) -> list[IndexerOffer]:
        raise NotImplementedError

    def add_indexer(self, name: str, tag: int) -> str | None:
        raise NotImplementedError
