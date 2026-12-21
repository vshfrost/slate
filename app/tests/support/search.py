"""Фейки Prowlarr і каталогу назв для BDD: віддають задане й запамʼятовують запити (мережі нема)."""

from application.ports.media import (
    CatalogUnavailable,
    IndexUnavailable,
    TitleCatalog,
    TitleMatch,
    WorkDetails,
)
from domain.search.relevance import Work
from domain.search.releases import FoundRelease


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


class FakeCatalog:
    def __init__(self) -> None:
        # (назва, мова) → твір
        self.matches: dict[tuple[str, str], TitleMatch] = {}
        self.finds: list[tuple[str, int | None, str]] = []
        self.runtime: int | None = None
        self.episodes: int | None = None
        self.work = WorkDetails()
        self.season = 1  # найновіший сезон серіалу
        self.seasons: set[int] = set()  # сезони серіалу; порожньо — невідомо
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

    async def runtime_min(self, match: TitleMatch) -> int | None:
        if self.real is not None:
            return await self.real.runtime_min(match)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.runtime

    async def details(self, match: TitleMatch) -> WorkDetails:
        if self.real is not None:
            return await self.real.details(match)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.work

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        if self.real is not None:
            return await self.real.season_episodes(tmdb_id, season)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.episodes

    async def newest_season(self, tmdb_id: int) -> int:
        if self.real is not None:
            return await self.real.newest_season(tmdb_id)
        if self.down:
            raise CatalogUnavailable("Каталог не відповідає")
        return self.season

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
            year=self.work.year,
            seasons=frozenset(self.seasons),
        )
