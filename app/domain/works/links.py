"""Посилання на сторінку твору в TMDB (українською)."""

from string import ascii_letters, digits
from typing import Literal

_SITE = "https://www.themoviedb.org"
_LANGUAGE = "language=uk-UA"
_PLAIN = frozenset(ascii_letters + digits + "-._~")  # не кодуються (RFC 3986)


def tmdb_url(
    kind: Literal["movie", "tv"] | None, tmdb_id: int | None, title: str
) -> str:
    """Сторінка фільму чи серіалу; без id твору — пошук за назвою."""
    if kind is not None and tmdb_id is not None:
        return f"{_SITE}/{kind}/{tmdb_id}?{_LANGUAGE}"
    return f"{_SITE}/search?query={_encoded(title)}&{_LANGUAGE}"


def _encoded(text: str) -> str:
    """Відсоткове кодування UTF-8; `urllib` у core заборонений."""
    return "".join(chr(b) if chr(b) in _PLAIN else f"%{b:02X}" for b in text.encode())
