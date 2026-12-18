"""Каталог назв на Jellyfin: RemoteSearch бере назву, рік, постер і id TMDB з бібліотеки Jellyfin."""

from application.ports.media import TitleCatalog, TitleMatch, WorkDetails


class JellyfinCatalog:
    def __init__(
        self, *, base_url: str, api_key: str, timeout: float, tmdb: TitleCatalog
    ) -> None:
        self._tmdb = tmdb

    async def find(
        self, title: str, year: int | None, language: str
    ) -> TitleMatch | None:
        return None

    async def details(self, match: TitleMatch) -> WorkDetails:
        raise NotImplementedError

    async def runtime_min(self, match: TitleMatch) -> int | None:
        raise NotImplementedError

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        raise NotImplementedError

    async def newest_season(self, tmdb_id: int) -> int:
        raise NotImplementedError
