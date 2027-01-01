"""Фейки Prowlarr і каталогу назв для BDD: віддають задане й запамʼятовують запити (мережі нема)."""

from typing import Literal

from application.ports.media import (
    CardDetails,
    CatalogUnavailable,
    IndexUnavailable,
    SeasonFacts,
    TitleCatalog,
    TitleMatch,
    TrackerState,
    WorkDetails,
)
from domain.search.releases import FoundRelease
from domain.search.relevance import Work


class FakeIndex:
    def __init__(self) -> None:
        self.releases: dict[str, list[FoundRelease]] = {}
        self.queries: list[str] = []
        self.failing: set[str] = set()
        self.down = False
        self.crash = False

    async def search(self, query: str) -> list[FoundRelease]:
        self.queries.append(query)
        if self.crash:
            raise RuntimeError("несподіваний збій")
        if self.down or query in self.failing:
            raise IndexUnavailable("Prowlarr не відповідає")
        return list(self.releases.get(query, []))

    async def states(self) -> list[TrackerState]:
        """Як справжній Prowlarr, що є і індексом, і переліком станів трекерів: усі трекери справні."""
        return []


class FakeCatalog:
    def __init__(self) -> None:
        # (назва, мова) → твір
        self.matches: dict[tuple[str, str], TitleMatch] = {}
        self.finds: list[tuple[str, int | None, str]] = []
        self.searched: list[tuple[str, int | None, str]] = []  # запити `candidates`
        self.by_ids: list[tuple[str, int]] = []  # запити `by_id`
        # (назва, мова) → схожі твори для питання перед листом очікування; нема — лише `matches`.
        self.options: dict[tuple[str, str], list[TitleMatch]] = {}
        # id TMDB → назви й рік для `details`; нема — `work`.
        self.works: dict[int, WorkDetails] = {}
        # (тип, id TMDB) → твір для `by_id`; нема — каталог такого не знає.
        self.titles: dict[tuple[str, int], TitleMatch] = {}
        # id TMDB → рік твору для `facts`; нема — рік з `work`.
        self.years: dict[int, int | None] = {}
        self.runtime: int | None = None
        self.original: str | None = None  # мова оригіналу, ISO 639-3
        self.original_asked = 0
        self.episodes: int | None = None
        # Чи серіал ще виходить за TVmaze: `None` — TVmaze серіалу не знає.
        self.running: bool | None = None
        self.work = WorkDetails()
        self.card: CardDetails | None = (
            None  # що `card_details` віддає, доки нема `real`
        )
        self.season = 1  # найновіший сезон серіалу
        self.seasons: set[int] = set()  # сезони серіалу; порожньо — невідомо
        # id TMDB → сезони з датами виходу для `seasons`; нема — TVmaze серіалу не знає.
        self.season_dates: dict[int, list[SeasonFacts]] = {}
        self.seasons_asked: list[int] = []  # запити `seasons`
        self.seasons_down = (
            False  # лише TVmaze мовчить: `season_list(strict=True)` падає
        )
        self.down = False
        # Справжній каталог (адаптер проти фейкового сервісу) на місці фейка; доти все задає тест.
        self.real: TitleCatalog | None = None

    async def find(
        self, title: str, year: int | None, language: str
    ) -> TitleMatch | None:
        self.finds.append((title, year, language))
        if self.real is not None:
            return await self.real.find(title, year, language)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.matches.get((title, language))

    async def by_id(self, tmdb_id: int, kind: str) -> TitleMatch | None:
        self.by_ids.append((kind, tmdb_id))
        if self.real is not None:
            return await self.real.by_id(tmdb_id, kind)  # type: ignore[arg-type]
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.titles.get((kind, tmdb_id))

    async def candidates(
        self, title: str, year: int | None, language: str
    ) -> list[TitleMatch]:
        self.searched.append((title, year, language))
        if self.real is not None:
            return await self.real.candidates(title, year, language)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        if (title, language) in self.options:
            return list(self.options[(title, language)])
        found = self.matches.get((title, language))
        return [] if found is None else [found]

    async def runtime_min(self, match: TitleMatch) -> int | None:
        if self.real is not None:
            return await self.real.runtime_min(match)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        # Як у справжнього каталогу: тривалість фільму — лише за IMDb-id.
        if match.kind == "movie" and match.imdb_id is None:
            return None
        return self.runtime

    async def original_language(self, match: TitleMatch) -> str | None:
        self.original_asked += 1
        if self.real is not None:
            return await self.real.original_language(match)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.original

    async def details(self, match: TitleMatch) -> WorkDetails:
        if self.real is not None:
            return await self.real.details(match)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.works.get(match.tmdb_id, self.work)

    async def card_details(
        self, tmdb_id: int, kind: Literal["movie", "tv"]
    ) -> CardDetails | None:
        if self.real is not None:
            return await self.real.card_details(tmdb_id, kind)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.card

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        if self.real is not None:
            return await self.real.season_episodes(tmdb_id, season)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.episodes

    async def show_running(self, tmdb_id: int) -> bool | None:
        if self.real is not None:
            return await self.real.show_running(tmdb_id)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.running

    async def newest_season(self, tmdb_id: int) -> int:
        if self.real is not None:
            return await self.real.newest_season(tmdb_id)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.season

    async def season_list(
        self, tmdb_id: int, *, strict: bool = False
    ) -> list[SeasonFacts] | None:
        self.seasons_asked.append(tmdb_id)
        if self.real is not None:
            return await self.real.season_list(tmdb_id, strict=strict)
        if strict and self.seasons_down:
            raise CatalogUnavailable("TVmaze не відповідає")
        found = self.season_dates.get(tmdb_id)
        return None if found is None else list(found)

    async def facts(self, match: TitleMatch) -> Work:
        if self.real is not None:
            return await self.real.facts(match)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        asked = [name for (name, _), found in self.matches.items() if found == match]
        names = (*asked, match.title, self.work.ua, self.work.en)
        return Work(
            kind=match.kind,
            names=tuple(dict.fromkeys(name for name in names if name)),
            year=self.years.get(match.tmdb_id, self.work.year),
            seasons=frozenset(self.seasons),
            imdb_id=match.imdb_id or f"tt{match.tmdb_id}",
        )


class FakeTrackerStatus:
    """Стан трекерів Prowlarr: що задав тест; `down` — Prowlarr стану не віддав."""

    def __init__(self) -> None:
        self.trackers: list[TrackerState] = []
        self.down = False

    async def states(self) -> list[TrackerState]:
        if self.down:
            raise IndexUnavailable("Prowlarr не відповідає")
        return list(self.trackers)
