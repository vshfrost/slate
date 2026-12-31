"""Пошук тайтлів у каталозі: назва, рік, тип, постер і позначки «У колекції» та «В очікуванні»."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from application.ports.clock import Clock
from application.ports.media import CatalogUnavailable, TitleCatalog, TitleMatch
from application.ports.waitlist import WaitlistUnitOfWork
from application.ports.works import WorksUnitOfWork
from domain.search.errors import CatalogDown
from domain.search.releases import other_language, split_year
from domain.shared.errors import InvalidValue

LIMIT = 10
MAX_QUERY = 200
NO_QUERY = "Напиши, що шукати"
CATALOG_DOWN = "Каталог не відповідає. Спробуй пізніше."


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
    season: int | None = None  # сезон серіалу окремим тайтлом; `None` — фільм чи серіал цілком
    upcoming: bool = False  # сезон ще не вийшов (дати нема чи вона попереду)
    expandable: bool = False  # серіал, сезони якого ще не питали: вибір покаже їх


def rank_titles(
    title: str, year: int | None, found: Sequence[TitleMatch]
) -> list[TitleMatch]:
    """Найкращі збіги першими: рік із запиту, далі точна назва, далі назва, що з неї починається."""
    wanted = title.strip().casefold()

    def key(match: TitleMatch) -> tuple[bool, int]:
        name = match.title.strip().casefold()
        closeness = 0 if name == wanted else 1 if name.startswith(wanted) else 2
        return (year is not None and match.year != year, closeness)

    return sorted(found, key=key)


@dataclass(frozen=True, kw_only=True)
class SearchCatalog:
    uow: Callable[[], CatalogSearchUnitOfWork]
    catalog: TitleCatalog
    clock: Clock

    async def __call__(
        self, query: str, *, by_season: bool = False
    ) -> list[FoundTitle]:
        """Тайтли за назвою (з роком чи без).

        Raises: InvalidValue: порожній запит, до каталогу не питали.
            CatalogDown: каталог не відповів.
        """
        text = " ".join(query.split())[:MAX_QUERY]
        if not text:
            raise InvalidValue("query", NO_QUERY)
        title, year = split_year(text, self.clock.now().year)
        try:
            found = await self.catalog.candidates(title, year, other_language(title))
        except CatalogUnavailable as error:
            raise CatalogDown(CATALOG_DOWN) from error
        shown = rank_titles(title, year, found)[:LIMIT]
        async with self.uow() as tx:
            waiting = {(entry.kind, entry.tmdb_id) for entry in await tx.waitlist.all()}
            collected = {
                (match.kind, match.tmdb_id)
                for match in shown
                if await tx.works.by_tmdb(match.kind, match.tmdb_id) is not None
            }
        return [
            FoundTitle(
                tmdb_id=match.tmdb_id,
                kind=match.kind,
                title=match.title,
                year=match.year,
                poster=match.poster,
                in_collection=(match.kind, match.tmdb_id) in collected,
                in_waitlist=(match.kind, match.tmdb_id) in waiting,
            )
            for match in shown
        ]

    async def seasons_of(self, tmdb_id: int) -> list[FoundTitle]:
        """Сезони серіалу окремими тайтлами.

        Raises: InvalidValue: каталог такого серіалу не знає. CatalogDown: каталог не відповів.
        """
        raise NotImplementedError
