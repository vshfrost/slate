"""Вибір твору з відповіді Jellyfin (RemoteSearch): який результат брати, постер і рік."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

POSTER_SIZE = "w500"


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoteTitle:
    """Один результат пошуку Jellyfin; `premiere_date` — ISO-дата з часом чи порожньо."""

    name: str
    kind: Literal["movie", "tv"]
    tmdb_id: int | None
    production_year: int | None = None
    premiere_date: str = ""
    image_url: str | None = None
    imdb_id: str | None = None
    tvdb_id: str | None = None
    overview: str = ""


def pick_title(
    query: str, movies: Sequence[RemoteTitle], series: Sequence[RemoteTitle]
) -> RemoteTitle | None:
    """Твір із назвою, що точно збігається із запитом (регістр не важить); фільм раніше за серіал.

    Точного збігу нема — перший фільм, а коли фільмів нема, перший серіал. Без id TMDB результат не годиться.
    """
    usable = [title for title in (*movies, *series) if title.tmdb_id is not None]
    wanted = query.strip().casefold()
    exact = (title for title in usable if title.name.strip().casefold() == wanted)
    return next(exact, None) or next(iter(usable), None)


def poster_url(image_url: str | None) -> str | None:
    """Jellyfin віддає TMDB-постер оригінального розміру; чату вистачає `w500`."""
    if not image_url:
        return None
    return image_url.replace("/t/p/original/", f"/t/p/{POSTER_SIZE}/")


def release_year(production_year: int | None, premiere_date: str) -> int | None:
    """Рік випуску; у серіалів `ProductionYear` часто нема — тоді рік дати прем'єри."""
    if production_year:
        return production_year
    year = premiere_date[:4]
    return int(year) if year.isdigit() else None
