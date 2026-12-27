"""Порти TorrServer (стрім і тимчасові торенти перевірки) та qBittorrent (прогрес скачування)."""

from dataclasses import dataclass
from typing import Protocol

from domain.releases.download_problem import Problem, TorrentState, problem_of
from domain.releases.library import TorrentFile


class TorrentsUnavailable(Exception):
    """TorrServer, qBittorrent чи .torrent-лінк не відповів. Текст без адрес і ключів."""


@dataclass(frozen=True, slots=True, kw_only=True)
class TorrentSource:
    """Роздача, готова до додавання: hash відомий ще до нього; `content` — вміст .torrent."""

    info_hash: str
    link: str
    content: bytes | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class DownloadTorrent:
    """Торент qBittorrent. `size` 0 — метадані magnet ще не прийшли."""

    info_hash: str
    name: str
    category: str
    progress: float  # 0..1
    size: int
    amount_left: int
    speed: int  # байт/с
    eta: int | None  # секунд; None — невідомо
    content_path: str = ""  # файл чи тека торента очима qBittorrent
    finished: bool = True  # файли на місці: не переносяться й не перевіряються
    state: TorrentState = TorrentState.ACTIVE
    idle_seconds: int | None = None  # скільки нема обміну даними; None — невідомо

    @property
    def problem(self) -> Problem | None:
        """Помилка чи зависання; `None` — усе гаразд (пауза, черга й перевірка — не помилки)."""
        return problem_of(
            self.state,
            progress=self.progress,
            speed=self.speed,
            idle_seconds=self.idle_seconds,
        )


__all__ = [
    "DownloadTorrent",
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

    async def peers(self, info_hash: str) -> int:
        """Скільки пірів знає TorrServer для торента; 0 — нема жодного."""
        ...

    async def remove(self, info_hash: str) -> None: ...

    def stream_url(self, info_hash: str, file_id: int) -> str: ...

    async def viewed(self, info_hash: str) -> set[int]:
        """id переглянутих файлів."""
        ...

    async def mark_viewed(self, info_hash: str, file_id: int) -> None: ...

    async def rename(self, info_hash: str, title: str) -> None:
        """Нова назва торента; постер лишається."""
        ...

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

    async def torrents(self) -> list[DownloadTorrent]:
        """Усі торенти qBittorrent, чужі категорії теж."""
        ...

    async def free_space(self) -> int | None:
        """Вільне місце на диску скачувань, байт; `None` — невідомо."""
        ...

    async def add(
        self, source: TorrentSource, name: str, category: str, folder: str = ""
    ) -> None:
        """Ставить на скачування послідовно, перші й останні шматки першими.

        `folder` — підтека теки скачувань (`movies`, `shows`); порожньо — сама тека.
        """
        ...

    async def ready_from_start(self, info_hash: str) -> int | None:
        """Скільки відсотків готово підряд з першого шматка; `None` — невідомо."""
        ...

    async def stop(self, info_hash: str) -> None:
        """Зупиняє торент: файл більше не читається й не докачується."""
        ...

    async def remove(self, info_hash: str, *, with_files: bool) -> None: ...
