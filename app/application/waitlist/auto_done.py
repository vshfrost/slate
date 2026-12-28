"""Чим закінчилось автододавання: стрім записано, скачування дочекалось, роздача не вдалась."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.library import MediaServer
from application.ports.messenger import Messenger
from application.ports.remux import MediaFiles
from application.ports.torrents import Downloads, DownloadTorrent
from application.ports.viewing import ViewingUnitOfWork
from application.ports.waitlist import WaitlistUnitOfWork


class Outcome(Enum):
    ACTIVE = "active"  # скачане стало версією (чи запису з листа вже нема)
    LATER = "later"  # Jellyfin мовчить: перевірити пізніше, нічого не чіпаючи
    DROPPED = "dropped"  # роздачу прибрано: вона не читається чи вже не підходить


@dataclass(frozen=True, kw_only=True)
class AutoDone:
    uow: Callable[[], WaitlistUnitOfWork]
    viewing: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    clock: Clock
    downloads: Downloads
    media_server: MediaServer
    files: MediaFiles | None  # None — теки скачувань нема

    async def streamed(self, payload: Mapping[str, JsonValue]) -> None:
        """Стрім записано: запис шукає краще, людині — повідомлення."""
        raise NotImplementedError

    async def failed(
        self, payload: Mapping[str, JsonValue], reason: str, refuse: bool
    ) -> None:
        """Роздачу не додано: причина в записі; `refuse` — вона не читається, її більше не беремо."""
        raise NotImplementedError

    async def activate(
        self, payload: Mapping[str, JsonValue], torrent: DownloadTorrent
    ) -> Outcome:
        """Скачування завершилось: чи стане воно версією."""
        raise NotImplementedError
