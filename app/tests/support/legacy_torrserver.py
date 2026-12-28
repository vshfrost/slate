"""TorrServer після переїзду для BDD: у ньому стан старого (скопійована база), віддає список, файли й позначки.

Застосунок ходить до нього справжнім адаптером `TorrServer`; мережу підміняє `urllib.request.urlopen`.
Решту запитів (Jellyfin) бере той фейк, що стояв до нього.
"""

import io
import json
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from email.message import Message
from typing import Any

import pytest

BASE_URL = "http://torrserver.test:8090"
GB = 1024**3


def hash_of(alias: str) -> str:
    """Сталий вигаданий hash за однолітерним імʼям торента в сценарії."""
    return alias * 40


@dataclass
class OldTorrent:
    hash: str
    title: str
    size: int
    timestamp: int
    poster: str = ""


@dataclass
class LegacyTorrServer:
    torrents: list[OldTorrent] = field(default_factory=list)
    files: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    marks: dict[str, set[int]] = field(default_factory=dict)
    dead: set[str] = field(default_factory=set)  # hash: файлів не віддає
    down: bool = False
    dies_after_files: int | None = (
        None  # після стількох списків файлів перестає відповідати
    )
    calls: list[str] = field(default_factory=list)  # «list», «files», інше — запис
    refreshes: int = 0
    refresh_fails: bool = False

    def add(
        self, alias: str, title: str, size: float, added: str, poster: str = ""
    ) -> None:
        self.torrents.append(
            OldTorrent(
                hash=hash_of(alias),
                title=title,
                size=round(size * GB),
                timestamp=int(
                    datetime.fromisoformat(f"{added}T12:00:00+00:00").timestamp()
                ),
                poster=poster,
            )
        )

    def install(self, monkeypatch: pytest.MonkeyPatch, jellyfin_url: str) -> None:
        """Підмінює мережу й задає адресу TorrServer."""
        rest: Callable[..., Any] = urllib.request.urlopen

        def urlopen(request: Any, timeout: float | None = None) -> Any:
            url = request if isinstance(request, str) else request.full_url
            if url.startswith(BASE_URL):
                return self._answer(request, url)
            if url == f"{jellyfin_url}/Library/Refresh":
                if self.refresh_fails:
                    raise urllib.error.URLError("refused")
                self.refreshes += 1
                return io.BytesIO(b"")
            return rest(request, timeout=timeout)

        monkeypatch.setattr(urllib.request, "urlopen", urlopen)
        monkeypatch.setenv("SLATE_TORRSERVER_URL", BASE_URL)

    def _answer(self, request: Any, url: str) -> io.BytesIO:
        if self.down:
            raise urllib.error.URLError("refused")
        parts = urllib.parse.urlsplit(url)
        query = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
        if parts.path == "/stream" and set(query) == {"link", "stat"}:
            return self._files(url, query["link"][0])
        body = json.loads(request.data) if request.data else {}
        if parts.path == "/torrents" and body == {"action": "list"}:
            self.calls.append("list")
            return _json([self._status(t) for t in self.torrents])
        self.calls.append(f"{parts.path} {body.get('action', parts.query)}".strip())
        raise urllib.error.HTTPError(url, 400, "unexpected", Message(), None)

    def _files(self, url: str, info_hash: str) -> io.BytesIO:
        self.calls.append("files")
        if info_hash in self.dead:
            raise urllib.error.HTTPError(url, 500, "timeout", Message(), None)
        files = self.files.get(
            info_hash,
            [
                {"id": 1, "path": "Film/info.nfo", "length": 5000},
                {"id": 2, "path": "Film/film.mkv", "length": 18 * GB},
            ],
        )
        if self.dies_after_files is not None:
            self.dies_after_files -= 1
            self.down = self.dies_after_files <= 0
        return _json({"hash": info_hash, "file_stats": files})

    def _status(self, torrent: OldTorrent) -> dict[str, Any]:
        return {
            "hash": torrent.hash,
            "title": torrent.title,
            "poster": torrent.poster,
            "torrent_size": torrent.size,
            "timestamp": torrent.timestamp,
            "stat": 5,
            "stat_string": "Torrent in db",
        }


def _json(payload: object) -> io.BytesIO:
    return io.BytesIO(json.dumps(payload).encode())
