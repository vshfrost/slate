"""Порт читання стіни борди: твори, додавання й перегляди одним зрізом."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class WallWork:
    id: UUID
    title: str
    other_title: str
    year: int | None
    has_poster: bool


@dataclass(frozen=True, slots=True)
class WallAddition:
    """Додавання (стрім чи скачування); `work_id` `None` — твору нема, лише назва роздачі."""

    work_id: UUID | None
    title: str
    info_hash: str
    added_at: datetime


@dataclass(frozen=True, slots=True)
class WallPlayed:
    """Запис «переглянуто» з Jellyfin; `work_id` `None` — твір невідомий."""

    work_id: UUID | None
    title: str
    year: int | None
    played_at: datetime


class WallRepository(Protocol):
    async def works(self) -> list[WallWork]: ...

    async def additions(self) -> list[WallAddition]: ...

    async def played(self) -> list[WallPlayed]: ...


class WallUnitOfWork(UnitOfWork, Protocol):
    @property
    def wall(self) -> WallRepository: ...
