"""Серіали на TVmaze API: кількість серій сезонів і тривалість серії за IMDb- чи TVDB-id, без ключа."""

import asyncio
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlencode

from application.ports.media import CatalogUnavailable, SeasonFacts
from infrastructure.media.http import RequestFailed, get_json

NOT_FOUND = 404
RUNNING = "Running"
JAPAN = "JP"


@dataclass(frozen=True, slots=True)
class TvmazeShow:
    id: int
    runtime_min: int | None
    running: bool | None  # `status` TVmaze «Running»; `None` — відповідь без статусу
    genres: list[str] | None = None  # англійською, як віддає TVmaze; `None` — без поля


class TvmazeShows:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def find(self, *, imdb: str | None, tvdb: str | None) -> TvmazeShow | None:
        """Серіал за IMDb-id, а без нього — за TVDB-id; `None` — id нема або TVmaze серіалу не знає."""
        if imdb:
            query = {"imdb": imdb}
        elif tvdb:
            query = {"thetvdb": tvdb}
        else:
            return None
        show = await self._get(f"/lookup/shows?{urlencode(query)}")
        if not isinstance(show, dict) or not isinstance(show.get("id"), int):
            return None
        runtime = show.get("averageRuntime") or show.get("runtime")
        status = show.get("status")
        genres = show.get("genres")
        return TvmazeShow(
            id=show["id"],
            runtime_min=runtime if isinstance(runtime, int) else None,
            running=status == RUNNING if isinstance(status, str) else None,
            genres=[g for g in genres if isinstance(g, str)]
            if isinstance(genres, list)
            else None,
        )

    async def seasons(self, show_id: int) -> dict[int, int | None]:
        """Номер сезону → кількість серій; `None` — серій ще не оголошено. Спецвипуски не рахуються."""
        answer = await self._get(f"/shows/{show_id}/seasons")
        found: dict[int, int | None] = {}
        for item in answer if isinstance(answer, list) else []:
            number, count = item.get("number"), item.get("episodeOrder")
            if isinstance(number, int) and number > 0:
                found[number] = count if isinstance(count, int) and count > 0 else None
        return found

    async def season_dates(self, show_id: int) -> list[SeasonFacts]:
        """Сезони з датою виходу (`premiereDate`; `None` — дати нема чи вона хибна) і кількістю серій, за номером. Спецвипуски не рахуються."""
        answer = await self._get(f"/shows/{show_id}/seasons")
        found: list[SeasonFacts] = []
        for item in answer if isinstance(answer, list) else []:
            number, day = item.get("number"), item.get("premiereDate")
            count = item.get("episodeOrder")
            if isinstance(number, int) and number > 0:
                found.append(
                    SeasonFacts(
                        number=number,
                        premiere=_day(day),
                        episodes=count
                        if isinstance(count, int) and count > 0
                        else None,
                    )
                )
        return sorted(found, key=lambda season: season.number)

    async def romaji_names(self, show_id: int) -> list[str]:
        """Назви серіалу з країною `JP` (`akas`): японська назва латинкою; решту країн не беремо."""
        answer = await self._get(f"/shows/{show_id}/akas")
        names: list[str] = []
        for item in answer if isinstance(answer, list) else []:
            country, name = item.get("country"), item.get("name")
            if (
                isinstance(country, dict)
                and country.get("code") == JAPAN
                and isinstance(name, str)
                and name.strip()
            ):
                names.append(name.strip())
        return names

    async def _get(self, path: str) -> Any:
        try:
            return await asyncio.to_thread(
                get_json,
                "TVmaze",
                f"{self._base_url}{path}",
                headers={},
                timeout=self._timeout,
            )
        except RequestFailed as error:
            if error.status == NOT_FOUND:
                return None
            raise CatalogUnavailable(str(error)) from None


def _day(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
