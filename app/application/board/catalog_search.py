"""Пошук тайтлів у каталозі: назва, рік, тип, постер і позначки «У колекції» та «В очікуванні»."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from application.ports.clock import Clock
from application.ports.media import TitleCatalog, TitleMatch
from application.ports.waitlist import WaitlistUnitOfWork
from application.ports.works import WorksUnitOfWork


class CatalogSearchUnitOfWork(WorksUnitOfWork, WaitlistUnitOfWork, Protocol):
    """Твори колекції й лист очікування в одній транзакції."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FoundTitle:
    tmdb_id: int
    kind: Literal["movie", "tv"]
    title: str
    year: int | None
    poster: str | None
    in_collection: bool
    in_waitlist: bool


def rank_titles(
    title: str, year: int | None, found: Sequence[TitleMatch]
) -> list[TitleMatch]:
    """Найкращі збіги першими: рік із запиту, далі точна назва, далі назва, що з неї починається."""
    raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class SearchCatalog:
    uow: Callable[[], CatalogSearchUnitOfWork]
    catalog: TitleCatalog
    clock: Clock

    async def __call__(self, query: str) -> list[FoundTitle]:
        raise NotImplementedError
