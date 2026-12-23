"""Розбір файлу `.torrent`: назва, файли, hash (чисті функції).

Адреси трекерів не читаються: вони не потрапляють ні в результат, ні в помилки.
"""

import hashlib
from dataclasses import dataclass

from domain.releases.library import TorrentFile, feature_files

MAX_TORRENT = 10 * 1024 * 1024
NOT_TORRENT = "це не файл .torrent"
BROKEN = "файл .torrent пошкоджено"
TOO_BIG = "файл .torrent більший за 10 МБ"
NO_VIDEO = "у торренті нема відео"
_MAX_DEPTH = 32


class RefusedTorrent(Exception):
    """Файл не годиться; текст можна показати людині."""


@dataclass(frozen=True, slots=True)
class TorrentInfo:
    name: str
    info_hash: str
    files: tuple[TorrentFile, ...]  # id — номер файлу з одиниці, як у TorrServer

    @property
    def size(self) -> int:
        return sum(f.length for f in self.files)


type _Value = int | bytes | list[_Value] | dict[bytes, _Value]


class _Reader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.at = 0
        self.spans: dict[bytes, tuple[int, int]] = {}  # ключі верхнього словника

    def value(self, depth: int = 0) -> _Value:
        if depth > _MAX_DEPTH:
            raise ValueError
        kind = self.data[self.at : self.at + 1]
        if kind == b"i":
            return self._integer()
        if kind == b"l":
            self.at += 1
            items: list[_Value] = []
            while self.data[self.at : self.at + 1] != b"e":
                items.append(self.value(depth + 1))
            self.at += 1
            return items
        if kind == b"d":
            self.at += 1
            entries: dict[bytes, _Value] = {}
            while self.data[self.at : self.at + 1] != b"e":
                key = self._string()
                start = self.at
                entries[key] = self.value(depth + 1)
                if depth == 0:
                    self.spans[key] = (start, self.at)
            self.at += 1
            return entries
        return self._string()

    def _integer(self) -> int:
        stop = self.data.index(b"e", self.at)
        number = int(self.data[self.at + 1 : stop])
        self.at = stop + 1
        return number

    def _string(self) -> bytes:
        colon = self.data.index(b":", self.at)
        size = int(self.data[self.at : colon])
        stop = colon + 1 + size
        if size < 0 or stop > len(self.data):
            raise ValueError
        self.at = stop
        return self.data[colon + 1 : stop]


def _text(value: _Value | None) -> str:
    if not isinstance(value, bytes):
        raise RefusedTorrent(BROKEN)
    return value.decode("utf-8", errors="replace").replace("\x00", "").strip()


def _length(value: _Value | None) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise RefusedTorrent(BROKEN)
    return value


def _files(info: dict[bytes, _Value], name: str) -> tuple[TorrentFile, ...]:
    listed = info.get(b"files")
    if listed is None:
        return (TorrentFile(1, _length(info.get(b"length")), name),)
    if not isinstance(listed, list):
        raise RefusedTorrent(BROKEN)
    files = []
    for number, item in enumerate(listed, start=1):
        path = item.get(b"path") if isinstance(item, dict) else None
        if not isinstance(item, dict) or not isinstance(path, list):
            raise RefusedTorrent(BROKEN)
        parts = [_text(p) for p in path]
        if not parts or not all(parts):
            raise RefusedTorrent(BROKEN)
        files.append(
            TorrentFile(number, _length(item.get(b"length")), "/".join([name, *parts]))
        )
    return tuple(files)


def parse_torrent(content: bytes) -> TorrentInfo:
    """Назва, файли й hash; `RefusedTorrent` — не torrent, пошкоджений, завеликий чи без відео."""
    if len(content) > MAX_TORRENT:
        raise RefusedTorrent(TOO_BIG)
    if content[:1] != b"d":
        raise RefusedTorrent(NOT_TORRENT)
    reader = _Reader(content)
    try:
        top = reader.value()
    except ValueError, IndexError, RecursionError:
        raise RefusedTorrent(BROKEN) from None
    if reader.at != len(content) or not isinstance(top, dict):
        raise RefusedTorrent(BROKEN)
    info = top.get(b"info")
    if not isinstance(info, dict):
        raise RefusedTorrent(NOT_TORRENT)
    name = _text(info.get(b"name.utf-8") or info.get(b"name"))
    files = _files(info, name)
    start, stop = reader.spans[b"info"]
    if not name or not files or sum(f.length for f in files) <= 0:
        raise RefusedTorrent(BROKEN)
    if not feature_files(files):
        raise RefusedTorrent(NO_VIDEO)
    return TorrentInfo(
        name=name,
        info_hash=hashlib.sha1(content[start:stop], usedforsecurity=False).hexdigest(),
        files=files,
    )
