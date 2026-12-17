"""Каталог назв на TMDB API v3."""

import asyncio
from typing import Any
from urllib.parse import urlencode

from application.ports.media import CatalogUnavailable, TitleMatch, WorkDetails
from infrastructure.media.http import RequestFailed, get_json

POSTER_BASE = "https://image.tmdb.org/t/p/w500"


class TmdbCatalog:
    def __init__(self, *, base_url: str, api_key: str, timeout: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._timeout = timeout

    async def find(
        self, title: str, year: int | None, language: str
    ) -> TitleMatch | None:
        params = {"query": title, "language": language, "include_adult": "false"}
        if year is not None:
            params["year"] = str(year)
        answer = await self._get("/search/multi", params)
        for item in answer.get("results") or []:
            kind = item.get("media_type")
            name = str(item.get("title") or item.get("name") or "").strip()
            if kind not in ("movie", "tv") or not name:
                continue
            poster = item.get("poster_path")
            return TitleMatch(
                tmdb_id=int(item["id"]),
                kind=kind,
                title=name,
                poster=f"{POSTER_BASE}{poster}" if poster else None,
            )
        return None

    async def runtime_min(self, match: TitleMatch) -> int | None:
        details = await self._get(f"/{match.kind}/{match.tmdb_id}", {})
        if match.kind == "movie":
            return details.get("runtime") or None
        # episode_run_time у TMDB для більшості серіалів порожній.
        times = details.get("episode_run_time") or []
        last = details.get("last_episode_to_air") or {}
        return (times[0] if times else last.get("runtime")) or None

    async def details(self, match: TitleMatch) -> WorkDetails:
        path = f"/{match.kind}/{match.tmdb_id}"
        ukrainian = await self._get(path, {"language": "uk-UA"})
        english = await self._get(path, {"language": "en-US"})
        date = str(english.get("release_date") or english.get("first_air_date") or "")
        return WorkDetails(
            ua=str(ukrainian.get("title") or ukrainian.get("name") or "").strip(),
            en=str(english.get("title") or english.get("name") or "").strip(),
            year=int(date[:4]) if date[:4].isdigit() else None,
        )

    async def season_episodes(self, tmdb_id: int, season: int) -> int | None:
        details = await self._get(f"/tv/{tmdb_id}", {})
        return next(
            (
                entry.get("episode_count") or None
                for entry in details.get("seasons") or []
                if entry.get("season_number") == season
            ),
            None,
        )

    async def newest_season(self, tmdb_id: int) -> int:
        details = await self._get(f"/tv/{tmdb_id}", {})
        numbers = [
            entry.get("season_number") or 0 for entry in details.get("seasons") or []
        ]
        newest = max(numbers, default=0)
        return newest or int(details.get("number_of_seasons") or 1)

    async def _get(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        if not self._api_key:
            raise CatalogUnavailable("Ключ TMDB не задано")
        query = urlencode({"api_key": self._api_key, **params})
        try:
            answer = await asyncio.to_thread(
                get_json,
                "TMDB",
                f"{self._base_url}{path}?{query}",
                headers={},
                timeout=self._timeout,
            )
        except RequestFailed as error:
            raise CatalogUnavailable(str(error)) from None
        if not isinstance(answer, dict):
            raise CatalogUnavailable("TMDB відповів не обʼєктом")
        return answer
