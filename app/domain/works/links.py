"""Посилання на сторінку твору в TMDB (українською)."""

from typing import Literal
from urllib.parse import quote

_SITE = "https://www.themoviedb.org"
_LANGUAGE = "language=uk-UA"


def tmdb_url(
    kind: Literal["movie", "tv"] | None, tmdb_id: int | None, title: str
) -> str:
    """Сторінка фільму чи серіалу; без id твору — пошук за назвою."""
    if kind is not None and tmdb_id is not None:
        return f"{_SITE}/{kind}/{tmdb_id}?{_LANGUAGE}"
    return f"{_SITE}/search?query={quote(title, safe='')}&{_LANGUAGE}"
