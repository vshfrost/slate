"""Порти TorrServer (стрім і тимчасові торенти перевірки) та qBittorrent (прогрес скачування)."""

from dataclasses import dataclass
from typing import Protocol

from domain.releases.library import TorrentFile


class TorrentsUnavailable(Exception):
    """TorrServer, qBittorrent чи .torrent-лінк не відповів. Текст без адрес і ключів."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TorrentSource:
    """Роздача, готова до додавання: hash відомий ще до нього; `content` — вміст .torrent."""

    info_hash: str
    link: str
    content: bytes | None = None


__all__ = [
    "Downloads",
    "TorrentFile",
    "TorrentSource",
    "TorrentStreamer",
    "TorrentsUnavailable",
]


class TorrentStreamer(Protocol):
    async def listed(self) -> dict[str, str]:
        """hash → назва торентів TorrServer."""
        ...

    async def load(self, link: str, within: float) -> TorrentSource:
        """magnet читається з лінка, .torrent-лінк завантажується."""
        ...

    async def add(
        self, source: TorrentSource, title: str, within: float, *, keep: bool = False
    ) -> None:
        """Додає торент; `keep` — зберегти в базі TorrServer (стрім), інакше тимчасовий."""
        ...

    async def files(self, info_hash: str, within: float) -> list[TorrentFile]:
        """Чекає список файлів до `within` секунд; не дочекався — порожній список."""
        ...

    async def remove(self, info_hash: str) -> None: ...

    def stream_url(self, info_hash: str, file_id: int) -> str: ...

    async def preload(self, info_hash: str, file_id: int) -> None:
        """Просить TorrServer наповнити буфер файлу; не чекає і не скаржиться на збій."""
        ...

    async def peak_speed(self, info_hash: str, within: float) -> float | None:
        """Найбільша швидкість завантаження за `within` секунд, Мбіт/с; `None` — торента нема."""
        ...


class Downloads(Protocol):
    async def progress(self) -> dict[str, float]:
        """hash → прогрес 0..1 торентів qBittorrent."""
        ...
