"""Порт історії переглянутого й журналу замірів швидкості."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId
from domain.viewing.speed_calibration import SpeedSample


@dataclass(frozen=True, slots=True, kw_only=True)
class View:
    """Хто, що, в якій якості, з якого трекера й коли поставив на стрім чи скачування."""

    id: UUID
    user_id: UserId
    title: str
    quality: str
    tracker: str
    info_hash: str
    watched_at: datetime
    downloaded: bool = False  # позначка «скачано»
    size: int = 0  # байт; лише для скачування
    note: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class HistoryEntry:
    """Запис історії для показу."""

    id: UUID
    title: str
    quality: str  # порожньо — записано вручну
    watched_at: datetime
    who: str  # імʼя з чату; порожньо — людина ще не писала
    role: str
    note: str


@dataclass(frozen=True, slots=True)
class JournalEntry:
    """Запис журналу додавань для показу."""

    title: str
    quality: str
    downloaded: bool  # скачування; інакше стрім
    watched_at: datetime
    who: str  # імʼя з чату; порожньо — людина ще не писала
    role: str


class ViewingRepository(Protocol):
    async def add_view(self, view: View) -> bool:
        """Повторний запис з тим самим id нічого не додає й повертає `False`."""
        ...

    async def recent(self, *, limit: int, offset: int) -> list[HistoryEntry]:
        """Найновіші першими."""
        ...

    async def journal(self, *, limit: int, offset: int) -> list[JournalEntry]:
        """Усі додавання, найновіші першими."""
        ...

    async def title_of(self, view_id: UUID) -> str | None: ...

    async def set_note(self, view_id: UUID, note: str) -> None: ...

    async def await_note(
        self, user_id: UserId, view_id: UUID, asked_at: datetime
    ) -> None:
        """Чекає нотатку від людини; попереднє очікування замінюється."""
        ...

    async def take_awaited_note(self, user_id: UserId) -> tuple[UUID, datetime] | None:
        """Знімає очікування й віддає `(запис, коли спитали)`."""
        ...

    async def downloaded_sizes(self, info_hashes: Collection[str]) -> dict[str, int]:
        """hash → розмір скачування з історії: поки qBittorrent його не знає."""
        ...

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> bool:
        """Повторний запис з тим самим id нічого не додає."""
        ...


class ViewingUnitOfWork(UnitOfWork, Protocol):
    @property
    def viewing(self) -> ViewingRepository: ...
