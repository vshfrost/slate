"""Пошук тайтлів у каталозі: назва, рік, тип, постер і позначки «У колекції» та «В очікуванні»."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

from application.ports.clock import Clock
from application.ports.media import (
    CatalogUnavailable,
    SeasonFacts,
    TitleCatalog,
    TitleMatch,
)
from application.ports.waitlist import WaitlistUnitOfWork
from application.ports.wall import WallUnitOfWork
from application.ports.works import WorksUnitOfWork
from application.search.selection import NO_TITLE
from domain.search.errors import CatalogDown
from domain.search.releases import other_language, split_season, split_year
from domain.search.relevance import named_seasons
from domain.shared.errors import InvalidValue

LIMIT = 10
MAX_QUERY = 200
NO_QUERY = "Напиши, що шукати"
CATALOG_DOWN = "Каталог не відповідає. Спробуй пізніше."


class CatalogSearchUnitOfWork(
    WorksUnitOfWork, WallUnitOfWork, WaitlistUnitOfWork, Protocol
):
    """Твори колекції, їхні додавання й лист очікування в одній транзакції."""


@dataclass(frozen=True, slots=True, kw_only=True)
class FoundTitle:
    tmdb_id: int
    kind: Literal["movie", "tv"]
    title: str
    year: int | None
    poster: str | None
    in_collection: bool
    in_waitlist: bool
    season: int | None = (
        None  # сезон серіалу окремим тайтлом; `None` — фільм чи серіал цілком
    )
    upcoming: bool = False  # сезон ще не вийшов (дати нема чи вона попереду)
    expandable: bool = False  # серіал, сезони якого ще не питали: вибір покаже їх


@dataclass(frozen=True, slots=True, kw_only=True)
class SeriesTitle:
    """Тайтл за `group=series`: серіал один раз, а не сезонами; `seasons` — кількість сезонів (`None` — фільм чи невідомо)."""

    tmdb_id: int
    kind: Literal["movie", "tv"]
    title: str
    year: int | None
    poster: str | None
    in_collection: bool
    in_waitlist: bool
    seasons: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SeriesSearchResult:
    """`title` — запит без номера сезону (рік лишається), `season` — розпізнаний номер чи `None`."""

    title: str
    season: int | None
    items: list[SeriesTitle]


@dataclass(frozen=True, slots=True, kw_only=True)
class SeasonRow:
    season: int
    episodes: int | None  # `None` — каталог серій не знає
    upcoming: bool
    in_collection: bool
    in_waitlist: bool


SeasonsStatus = Literal["ok", "none", "catalog_down"]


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


@dataclass(frozen=True, slots=True)
class _Entry:
    """Рядок відповіді до позначок: тайтл і, коли це сезон серіалу, його дані."""

    match: TitleMatch
    season: SeasonFacts | None = None
    expandable: bool = False


@dataclass(frozen=True, kw_only=True)
class SearchCatalog:
    uow: Callable[[], CatalogSearchUnitOfWork]
    catalog: TitleCatalog
    clock: Clock

    async def __call__(
        self, query: str, *, by_season: bool = False
    ) -> list[FoundTitle]:
        """Тайтли за назвою (з роком чи без).

        `by_season` — серіал, назва якого дослівно збігається із запитом, іде сезонами окремими тайтлами; решта серіалів
        лишаються одним тайтлом, який можна розкрити (`seasons_of`). Без нього кожен серіал — один тайтл.

        Raises: InvalidValue: порожній запит, до каталогу не питали.
            CatalogDown: каталог не відповів.
        """
        text = " ".join(query.split())[:MAX_QUERY]
        if not text:
            raise InvalidValue("query", NO_QUERY)
        title, year = split_year(text, self.clock.now().year)
        try:
            found = await self.catalog.candidates(title, year, other_language(title))
            shown = rank_titles(title, year, found)[:LIMIT]
            exact = await self._exact(title, shown) if by_season else set()
        except CatalogUnavailable as error:
            raise CatalogDown(CATALOG_DOWN) from error
        entries: list[_Entry] = []
        for match in shown:
            if match.tmdb_id in exact and match.kind == "tv":
                entries += await self._seasons(match)
            else:
                entries.append(
                    _Entry(match, expandable=by_season and match.kind == "tv")
                )
        return await self._found(entries)

    async def series(self, query: str) -> SeriesSearchResult:
        """Тайтли за назвою без номера сезону в кінці запиту: серіал один раз, із кількістю сезонів.

        Raises: InvalidValue: порожній запит, до каталогу не питали.
            CatalogDown: каталог не відповів.
        """
        text = " ".join(query.split())[:MAX_QUERY]
        if not text:
            raise InvalidValue("query", NO_QUERY)
        name, season = split_season(text)
        title, year = split_year(name, self.clock.now().year)
        try:
            found = await self.catalog.candidates(title, year, other_language(title))
            shown = rank_titles(title, year, found)[:LIMIT]
            counts = [
                len(await self.catalog.season_list(match.tmdb_id) or []) or None
                if match.kind == "tv"
                else None
                for match in shown
            ]
        except CatalogUnavailable as error:
            raise CatalogDown(CATALOG_DOWN) from error
        marked = await self._found([_Entry(match) for match in shown])
        items = [
            SeriesTitle(
                tmdb_id=one.tmdb_id,
                kind=one.kind,
                title=one.title,
                year=one.year,
                poster=one.poster,
                in_collection=one.in_collection,
                in_waitlist=one.in_waitlist,
                seasons=count,
            )
            for one, count in zip(marked, counts, strict=True)
        ]
        return SeriesSearchResult(title=name, season=season, items=items)

    async def season_grid(self, tmdb_id: int) -> tuple[SeasonsStatus, list[SeasonRow]]:
        """Сезони серіалу за зростанням номера, з кількістю серій і позначками.

        `none` — каталог відповів, але серіалу чи сезонів у ньому нема; `catalog_down` — Jellyfin чи TVmaze не відповіли.
        """
        try:
            match = await self.catalog.by_id(tmdb_id, "tv")
            found = (
                None
                if match is None
                else await self.catalog.season_list(tmdb_id, strict=True)
            )
        except CatalogUnavailable:
            return "catalog_down", []
        if match is None or not found:
            return "none", []
        facts = sorted(found, key=lambda season: season.number)
        marked = await self._found([_Entry(match, season) for season in facts])
        return "ok", [
            SeasonRow(
                season=one.season or 0,
                episodes=season.episodes,
                upcoming=one.upcoming,
                in_collection=one.in_collection,
                in_waitlist=one.in_waitlist,
            )
            for one, season in zip(marked, facts, strict=True)
        ]

    async def seasons_of(self, tmdb_id: int) -> list[FoundTitle]:
        """Сезони серіалу окремими тайтлами; сезонів TVmaze не дав — сам серіал одним тайтлом.

        Raises: InvalidValue: каталог такого серіалу не знає. CatalogDown: каталог не відповів.
        """
        try:
            match = await self.catalog.by_id(tmdb_id, "tv")
        except CatalogUnavailable as error:
            raise CatalogDown(CATALOG_DOWN) from error
        if match is None:
            raise InvalidValue("tmdb_id", NO_TITLE)
        return await self._found(await self._seasons(match))

    async def _exact(self, title: str, shown: Sequence[TitleMatch]) -> set[int]:
        """Серіали, назва яких (українська чи англійська) дослівно збігається із запитом без урахування регістру."""
        wanted = title.strip().casefold()
        found: set[int] = set()
        for match in shown:
            if match.kind != "tv":
                continue
            if match.title.strip().casefold() == wanted:
                found.add(match.tmdb_id)
                continue
            details = await self.catalog.details(match)
            if wanted in (details.ua.strip().casefold(), details.en.strip().casefold()):
                found.add(match.tmdb_id)
        return found

    async def _seasons(self, match: TitleMatch) -> list[_Entry]:
        """Сезони: що вже виходять — від найновішого, за ними ті, що ще не вийшли; нема даних — серіал цілком."""
        try:
            found = await self.catalog.season_list(match.tmdb_id)
        except CatalogUnavailable:
            found = None
        if not found:
            return [_Entry(match)]
        today = self.clock.now().date()

        def out(season: SeasonFacts) -> bool:
            return season.premiere is not None and season.premiere <= today

        aired = sorted((s for s in found if out(s)), key=lambda s: -s.number)
        coming = sorted((s for s in found if not out(s)), key=lambda s: s.number)
        return [_Entry(match, season) for season in (*aired, *coming)]

    async def _found(self, entries: Sequence[_Entry]) -> list[FoundTitle]:
        today = self.clock.now().date()
        async with self.uow() as tx:
            waiting = [(e.kind, e.tmdb_id, e.season) for e in await tx.waitlist.all()]
            additions = None
            owned: dict[tuple[str, int], frozenset[int] | None] = {}
            for entry in entries:
                key = (entry.match.kind, entry.match.tmdb_id)
                if key in owned:
                    continue
                work = await tx.works.by_tmdb(*key)
                if work is None:
                    owned[key] = None
                    continue
                if additions is None:
                    additions = await tx.wall.additions()
                covered: set[int] = set()
                for added in additions:
                    if added.work_id == work.id:
                        covered |= named_seasons(added.title) or {1}
                owned[key] = frozenset(covered)
        found = []
        for entry in entries:
            match, facts = entry.match, entry.season
            key = (match.kind, match.tmdb_id)
            seasons = owned[key]
            if facts is None:
                in_collection = seasons is not None
                in_waitlist = any(w[:2] == key for w in waiting)
            else:
                in_collection = seasons is not None and facts.number in seasons
                in_waitlist = (*key, facts.number) in waiting
            found.append(
                FoundTitle(
                    tmdb_id=match.tmdb_id,
                    kind=match.kind,
                    title=match.title,
                    year=match.year if facts is None else _year(facts),
                    poster=match.poster,
                    in_collection=in_collection,
                    in_waitlist=in_waitlist,
                    season=None if facts is None else facts.number,
                    upcoming=facts is not None
                    and (facts.premiere is None or facts.premiere > today),
                    expandable=entry.expandable,
                )
            )
        return found


def _year(facts: SeasonFacts) -> int | None:
    return None if facts.premiere is None else facts.premiere.year
