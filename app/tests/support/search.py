"""Фейки Prowlarr і TMDB для BDD: віддають задане й запамʼятовують запити (мережі нема)."""

from application.ports.media import (
    CatalogUnavailable,
    IndexUnavailable,
    TitleMatch,
    WorkDetails,
)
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
        self.down = False

    async def find(
        self, title: str, year: int | None, language: str
    ) -> TitleMatch | None:
        self.finds.append((title, year, language))
        if self.down:
            raise CatalogUnavailable("TMDB не відповідає")
        return self.matches.get((title, language))

    async def runtime_min(self, match: TitleMatch) -> int | None:
        if self.down:
            raise CatalogUnavailable("TMDB не відповідає")
        return self.runtime

    async def details(self, match: TitleMatch) -> WorkDetails:
        if self.down:
            raise CatalogUnavailable("TMDB не відповідає")
        return self.work

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        if self.down:
            raise CatalogUnavailable("TMDB не відповідає")
        return self.episodes

    async def newest_season(self, tmdb_id: int) -> int:
        if self.down:
            raise CatalogUnavailable("TMDB не відповідає")
        return self.season
