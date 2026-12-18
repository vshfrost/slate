"""Вибір твору з відповіді Jellyfin (RemoteSearch): який результат брати, постер і рік."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoteTitle:
    """Один результат пошуку Jellyfin; `premiere_date` — ISO-дата з часом чи порожньо."""

    name: str
    kind: Literal["movie", "tv"]
    tmdb_id: int | None
    production_year: int | None = None
    premiere_date: str = ""
    image_url: str | None = None


def pick_title(
    query: str, movies: Sequence[RemoteTitle], series: Sequence[RemoteTitle]
) -> RemoteTitle | None:
    raise NotImplementedError


def poster_url(image_url: str | None) -> str | None:
    raise NotImplementedError


def release_year(production_year: int | None, premiere_date: str) -> int | None:
    raise NotImplementedError
