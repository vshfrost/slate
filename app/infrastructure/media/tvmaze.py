"""Серіали на TVmaze API: кількість серій сезонів і тривалість серії за IMDb- чи TVDB-id, без ключа."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TvmazeShow:
    id: int
    runtime_min: int | None


class TvmazeShows:
    def __init__(self, *, base_url: str, timeout: float) -> None:
        self._base_url = base_url
        self._timeout = timeout

    async def find(self, *, imdb: str | None, tvdb: str | None) -> TvmazeShow | None:
        raise NotImplementedError

    async def seasons(self, show_id: int) -> dict[int, int | None]:
        raise NotImplementedError
