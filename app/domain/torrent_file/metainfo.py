"""Розбір файлу `.torrent`: назва, файли, hash (чисті функції)."""

from dataclasses import dataclass

from domain.releases.library import TorrentFile

MAX_TORRENT = 10485760
NOT_TORRENT = "це не файл .torrent"
BROKEN = "файл .torrent пошкоджено"
TOO_BIG = "файл .torrent більший за 10 МБ"
NO_VIDEO = "у торренті нема відео"


class RefusedTorrent(Exception):
    """Файл не годиться; текст можна показати людині."""


@dataclass(frozen=True, slots=True)
class TorrentInfo:
    name: str
    info_hash: str
    files: tuple[TorrentFile, ...]

    @property
    def size(self) -> int:
        return 0


def parse_torrent(content: bytes) -> TorrentInfo:
    raise NotImplementedError
