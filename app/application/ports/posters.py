"""Порт завантаження постера з TMDB."""

from typing import Protocol


class PosterUnavailable(Exception):
    """Постер не завантажився. Текст без адрес."""


class Posters(Protocol):
    async def fetch(self, url: str) -> bytes:
        """Raises: PosterUnavailable: адреса не відповіла."""
        ...
