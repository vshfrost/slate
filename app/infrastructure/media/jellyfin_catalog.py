"""Каталог назв на Jellyfin: RemoteSearch бере назву, рік, постер і id твору (TMDB, через Jellyfin) з бібліотеки Jellyfin.

Назву шукаємо мовою запиту, другу мову беремо за id TMDB. Тривалість фільму й мова оригіналу — з Wikidata (`wikidata`) за IMDb-id; тривалість серії, серії сезонів і найновіший сезон
серіалу — з TVmaze (`tvmaze`) за IMDb- чи TVDB-id із `ProviderIds` Jellyfin.
"""

import asyncio
from contextlib import suppress
from typing import Any, Literal

from application.ports.media import (
    CardDetails,
    CatalogUnavailable,
    MovieRuntimes,
    SeasonFacts,
    TitleMatch,
    WorkDetails,
)
from domain.search.catalog_pick import (
    RemoteTitle,
    pick_title,
    poster_url,
    release_year,
)
from domain.search.relevance import Work
from infrastructure.media.http import RequestFailed, post_json
from infrastructure.media.tvmaze import TvmazeShow, TvmazeShows

Kind = Literal["movie", "tv"]
PATHS: dict[Kind, str] = {"movie": "Movie", "tv": "Series"}
CANDIDATES = 10
NO_ITEM = "00000000-0000-0000-0000-000000000000"
# Назви для відбору роздач. Мови «xx» в TMDB нема, тож на неї приходить оригінальна назва.
NAME_LANGUAGES = ("uk", "ru", "en", "xx")


class JellyfinCatalog:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout: float,
        wikidata: MovieRuntimes,
        tvmaze: TvmazeShows,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout
        self._wikidata = wikidata
        self._tvmaze = tvmaze
        # Id IMDb і TVDB серіалів, які вже бачили у відповідях Jellyfin: tmdb_id → (imdb, tvdb).
        self._ids: dict[int, tuple[str | None, str | None]] = {}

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
        if picked.kind == "tv":
            self._ids[picked.tmdb_id] = (picked.imdb_id, picked.tvdb_id)
        named = await self._by_id(picked.kind, picked.tmdb_id, second)
        shown = named or picked
        return TitleMatch(
            tmdb_id=picked.tmdb_id,
            kind=picked.kind,
            title=shown.name,
            poster=poster_url(shown.image_url) or poster_url(picked.image_url),
            imdb_id=picked.imdb_id,
        )

    async def by_id(self, tmdb_id: int, kind: Kind) -> TitleMatch | None:
        # Назва — українська, а де її нема, англійська.
        found = await self._by_id(kind, tmdb_id, "uk") or await self._by_id(
            kind, tmdb_id, "en"
        )
        if found is None:
            return None
        if kind == "tv":
            self._ids[tmdb_id] = (found.imdb_id, found.tvdb_id)
        return TitleMatch(
            tmdb_id=tmdb_id,
            kind=kind,
            title=found.name,
            poster=poster_url(found.image_url),
            imdb_id=found.imdb_id,
            year=release_year(found.production_year, found.premiere_date),
        )

    async def candidates(
        self, title: str, year: int | None, language: str
    ) -> list[TitleMatch]:
        first = "en" if language[:2] == "uk" else "uk"
        found = await self._remote(title, year, first)
        if not found and year is not None:
            # Рік у запиті міг не збігтися з роком каталогу: показуємо те, що є, а вибирає людина.
            found = await self._remote(title, None, first)
        for item in found:
            if item.kind == "tv" and item.tmdb_id is not None:
                self._ids[item.tmdb_id] = (item.imdb_id, item.tvdb_id)
        return [
            TitleMatch(
                tmdb_id=item.tmdb_id,
                kind=item.kind,
                title=item.name,
                poster=poster_url(item.image_url),
                imdb_id=item.imdb_id,
                year=release_year(item.production_year, item.premiere_date),
            )
            for item in found[:CANDIDATES]
            if item.tmdb_id is not None
        ]

    async def _remote(
        self, title: str, year: int | None, language: str
    ) -> list[RemoteTitle]:
        info: dict[str, Any] = {"Name": title}
        if year is not None:
            info["Year"] = year
        movies = await self._search("movie", info, language)
        series = await self._search("tv", info, language)
        return [item for item in (*movies, *series) if item.tmdb_id is not None]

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
            overview=(ukrainian.overview if ukrainian else "")
            or (english.overview if english else ""),
        )

    async def card_details(self, tmdb_id: int, kind: Kind) -> CardDetails | None:
        """Опис (український, а де його нема, англійський), жанри англійською, тривалість фільму чи сезони серіалу.

        Фільм: жанри й тривалість з Wikidata за IMDb-id. Серіал: жанри й сезони з TVmaze.
        """
        ukrainian = await self._by_id(kind, tmdb_id, "uk")
        english = await self._by_id(kind, tmdb_id, "en")
        known = english or ukrainian
        if known is None:
            return None
        overview = (ukrainian.overview if ukrainian else "") or (
            english.overview if english else ""
        )
        if kind == "movie":
            if known.imdb_id is None:
                return CardDetails(overview=overview)
            genres, runtime_min = await self._wikidata.card_facts(known.imdb_id)
            return CardDetails(
                overview=overview, genres=genres, runtime_min=runtime_min
            )
        self._ids[tmdb_id] = (known.imdb_id, known.tvdb_id)
        show = await self._show(tmdb_id)
        if show is None:
            return CardDetails(overview=overview)
        seasons = await self._tvmaze.seasons(show.id)
        return CardDetails(
            overview=overview, genres=show.genres, seasons=len(seasons) or None
        )

    async def facts(self, match: TitleMatch) -> Work:
        names = [match.title]
        year = None
        imdb_id = None
        for language in NAME_LANGUAGES:
            title = await self._by_id(match.kind, match.tmdb_id, language)
            if title is None:
                continue
            names.append(title.name)
            year = year or release_year(title.production_year, title.premiere_date)
            imdb_id = imdb_id or title.imdb_id
        seasons: frozenset[int] = frozenset()
        if match.kind == "tv":
            # TVmaze мовчить — сезони невідомі, за ними нічого не відсіюємо, ромадзі нема.
            with suppress(CatalogUnavailable):
                show = await self._show(match.tmdb_id)
                if show is not None:
                    seasons, romaji = await self._season_set_and_romaji(show)
                    names += romaji
        return Work(
            kind=match.kind,
            names=tuple(dict.fromkeys(names)),
            year=year,
            seasons=seasons,
            imdb_id=imdb_id,
        )

    async def runtime_min(self, match: TitleMatch) -> int | None:
        if match.kind == "movie":
            if match.imdb_id is None:
                return None
            return await self._wikidata.runtime_min(match.imdb_id)
        try:
            show = await self._show(match.tmdb_id)
        except CatalogUnavailable:
            return None
        return None if show is None else show.runtime_min

    async def original_language(self, match: TitleMatch) -> str | None:
        if match.kind != "movie" or match.imdb_id is None:
            return None
        return await self._wikidata.original_language(match.imdb_id)

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        """Серій у сезоні; `None` — невідомо (нема id, TVmaze мовчить чи серій ще не оголошено)."""
        try:
            seasons = await self._seasons(tmdb_id)
        except CatalogUnavailable:
            return None
        return seasons.get(season)

    async def show_running(self, tmdb_id: int) -> bool | None:
        """Чи серіал ще виходить; `None` — TVmaze серіалу чи його статусу не знає."""
        show = await self._show(tmdb_id)
        return None if show is None else show.running

    async def newest_season(self, tmdb_id: int) -> int:
        """Найновіший сезон, зокрема анонсований; TVmaze серіалу не знає — перший.

        Raises: CatalogUnavailable: TVmaze не відповів, а вгадувати сезон не можна.
        """
        return max(await self._seasons(tmdb_id), default=1)

    async def season_list(
        self, tmdb_id: int, *, strict: bool = False
    ) -> list[SeasonFacts] | None:
        """Сезони з датами виходу; `None` — невідомо: нема id чи TVmaze серіалу не знає.

        TVmaze не відповів: без `strict` теж `None` (збій каталогу не валить пошук), зі `strict` — `CatalogUnavailable`.
        """
        try:
            show = await self._show(tmdb_id)
            found = [] if show is None else await self._tvmaze.season_dates(show.id)
        except CatalogUnavailable:
            if strict:
                raise
            return None
        return found or None

    async def _show(self, tmdb_id: int) -> TvmazeShow | None:
        if tmdb_id not in self._ids:
            title = await self._by_id("tv", tmdb_id, "en")
            if title is None:
                return None
            self._ids[tmdb_id] = (title.imdb_id, title.tvdb_id)
        imdb, tvdb = self._ids[tmdb_id]
        return await self._tvmaze.find(imdb=imdb, tvdb=tvdb)

    async def _season_set_and_romaji(
        self, show: TvmazeShow
    ) -> tuple[frozenset[int], list[str]]:
        """Сезони й ромадзі серіалу; кожне TVmaze питає окремо, збій одного не забирає друге."""
        seasons: frozenset[int] = frozenset()
        romaji: list[str] = []
        with suppress(CatalogUnavailable):
            seasons = frozenset(await self._tvmaze.seasons(show.id))
        with suppress(CatalogUnavailable):
            romaji = await self._tvmaze.romaji_names(show.id)
        return seasons, romaji

    async def _seasons(self, tmdb_id: int) -> dict[int, int | None]:
        show = await self._show(tmdb_id)
        return {} if show is None else await self._tvmaze.seasons(show.id)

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
        tvdb_id=str(ids.get("Tvdb") or "") or None,
        overview=str(item.get("Overview") or "").strip(),
    )
