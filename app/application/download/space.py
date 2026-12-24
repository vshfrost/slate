"""Скільки місця лишилося для нових скачувань: одне правило для видачі й для самого скачування."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.torrents import Downloads, DownloadTorrent
from application.ports.viewing import ViewingUnitOfWork
from application.settings.profile import CurrentProfile


@dataclass(frozen=True, slots=True)
class Space:
    limit: int  # ліміт скачувань із бази
    used: int  # скільки вже займають скачування slate
    free: int | None  # вільне місце на диску; `None` — qBittorrent не сказав
    pending: int  # що ще докачується

    @property
    def left(self) -> int:
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class SpaceLeft:
    viewing: Callable[[], ViewingUnitOfWork]
    downloads: Downloads
    profile: CurrentProfile

    async def measure(
        self, torrents: list[DownloadTorrent] | None = None
    ) -> Space | None:
        raise NotImplementedError
