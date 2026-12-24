"""Посилання на сторінку твору в TMDB (українською)."""

from typing import Literal


def tmdb_url(
    kind: Literal["movie", "tv"] | None, tmdb_id: int | None, title: str
) -> str:
    """Сторінка фільму чи серіалу; без id твору — пошук за назвою."""
    raise NotImplementedError
