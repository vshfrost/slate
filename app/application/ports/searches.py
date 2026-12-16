"""Порт сховища результатів пошуку: живуть 24 год, за ними працюють кнопки."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork

SEARCH_TTL = timedelta(hours=24)


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchRow:
    """Рядок видачі: усе для повідомлення й картки. `link` — без apikey, у чат не йде."""

    title: str
    link: str
    indexer: str
    size: int
    seeders: int
    res: str
    source: str
    hdr: str  # що покаже екран
    ua: bool
    advice: str


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchRecord:
    id: UUID
    query: str
    created_at: datetime
    message_id: str
    rows: tuple[SearchRow, ...]  # найкращі першими
    # Чи відома тривалість твору: без неї порада не скаже, чи роздача піде стрімом.
    rated: bool = False
    trailers: int = 0
    notes: tuple[str, ...] = ()


class SearchRepository(Protocol):
    async def save(self, record: SearchRecord) -> None:
        """Записує (повторно з тим самим id — замінює) й прибирає прострочені."""
        ...

    async def get(self, search_id: UUID) -> SearchRecord | None: ...


class SearchUnitOfWork(UnitOfWork, Protocol):
    @property
    def searches(self) -> SearchRepository: ...
