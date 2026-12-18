"""Каталог назв на Jellyfin: RemoteSearch бере назву, рік, постер і id TMDB з бібліотеки Jellyfin.

Назву шукаємо мовою запиту, другу мову беремо за id TMDB. Тривалість фільму — з Wikidata (`wikidata`) за IMDb-id, серії й тривалість серіалу лишаються за TMDB (`tmdb`).
"""

import asyncio
from typing import Any, Literal

from application.ports.media import (
    CatalogUnavailable,
    MovieRuntimes,
    TitleCatalog,
    TitleMatch,
    WorkDetails,
)
from domain.search.catalog_pick import (
    RemoteTitle,
    pick_title,
    poster_url,
    release_year,
)
from infrastructure.media.http import RequestFailed, post_json
from infrastructure.media.tvmaze import TvmazeShows

Kind = Literal["movie", "tv"]
PATHS: dict[Kind, str] = {"movie": "Movie", "tv": "Series"}
NO_ITEM = "00000000-0000-0000-0000-000000000000"


class JellyfinCatalog:
    def __init__(  # noqa: PLR0913 — адреса, ключ, таймаут і три джерела: TMDB, Wikidata, TVmaze
        self,
        *,
        base_url: str,
        api_key: str,
        timeout: float,
        tmdb: TitleCatalog,
        wikidata: MovieRuntimes,
        tvmaze: TvmazeShows | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout
        self._tmdb = tmdb
        self._wikidata = wikidata
        self._tvmaze = tvmaze

    async def find(
        self, title: str, year: int | None, language: str
    ) -> TitleMatch | None:
        second = language[:2]
        first = "en" if second == "uk" else "uk"
        info: dict[str, Any] = {"Name": title}
        if year is not None:
            info["Year"] = year
        movies = await self._search("movie", info, first)
        series = await self._search("tv", info, first)
        picked = pick_title(title, movies, series)
        if picked is None or picked.tmdb_id is None:
            return None
        named = await self._by_id(picked.kind, picked.tmdb_id, second)
        shown = named or picked
        return TitleMatch(
            tmdb_id=picked.tmdb_id,
            kind=picked.kind,
            title=shown.name,
            poster=poster_url(shown.image_url) or poster_url(picked.image_url),
            imdb_id=picked.imdb_id,
        )

    async def details(self, match: TitleMatch) -> WorkDetails:
        ukrainian = await self._by_id(match.kind, match.tmdb_id, "uk")
        english = await self._by_id(match.kind, match.tmdb_id, "en")
        dated = english or ukrainian
        return WorkDetails(
            ua=ukrainian.name if ukrainian else "",
            en=english.name if english else "",
            year=None
            if dated is None
            else release_year(dated.production_year, dated.premiere_date),
        )

    async def runtime_min(self, match: TitleMatch) -> int | None:
        if match.kind == "tv":
            return await self._tmdb.runtime_min(match)
        if match.imdb_id is None:
            return None
        return await self._wikidata.runtime_min(match.imdb_id)

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        return await self._tmdb.season_episodes(tmdb_id, season)

    async def newest_season(self, tmdb_id: int) -> int:
        return await self._tmdb.newest_season(tmdb_id)

    async def _by_id(
        self, kind: Kind, tmdb_id: int, language: str
    ) -> RemoteTitle | None:
        found = await self._search(
            kind, {"ProviderIds": {"Tmdb": str(tmdb_id)}}, language
        )
        return next((t for t in found if t.tmdb_id == tmdb_id), None)

    async def _search(
        self, kind: Kind, info: dict[str, Any], language: str
    ) -> list[RemoteTitle]:
        if not self._api_key:
            raise CatalogUnavailable("Ключ Jellyfin не задано")
        body = {
            "SearchInfo": {**info, "MetadataLanguage": language},
            "ItemId": NO_ITEM,
            "IncludeDisabledProviders": False,
        }
        try:
            answer = await asyncio.to_thread(
                post_json,
                "Jellyfin",
                f"{self._base_url}/Items/RemoteSearch/{PATHS[kind]}",
                body,
                headers={"Authorization": f'MediaBrowser Token="{self._api_key}"'},
                timeout=self._timeout,
            )
        except RequestFailed as error:
            raise CatalogUnavailable(str(error)) from None
        if not isinstance(answer, list):
            raise CatalogUnavailable("Jellyfin відповів не списком")
        return [t for item in answer if (t := _title(kind, item)) is not None]


def _title(kind: Kind, item: Any) -> RemoteTitle | None:
    if not isinstance(item, dict):
        return None
    name = str(item.get("Name") or "").strip()
    ids = item.get("ProviderIds")
    ids = ids if isinstance(ids, dict) else {}
    tmdb = str(ids.get("Tmdb") or "")
    year = item.get("ProductionYear")
    if not name:
        return None
    return RemoteTitle(
        name=name,
        kind=kind,
        tmdb_id=int(tmdb) if tmdb.isdigit() else None,
        production_year=year if isinstance(year, int) else None,
        premiere_date=str(item.get("PremiereDate") or ""),
        image_url=str(item["ImageUrl"]) if item.get("ImageUrl") else None,
        imdb_id=str(ids.get("Imdb") or "") or None,
    )
