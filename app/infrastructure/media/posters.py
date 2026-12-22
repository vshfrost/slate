"""Завантаження постерів з CDN TMDB (адреси приходять із каталогу назв)."""

import asyncio

from application.ports.posters import PosterUnavailable
from infrastructure.media.http import RequestFailed, get_bytes


class HttpPosters:
    def __init__(self, *, timeout: float) -> None:
        self._timeout = timeout

    async def fetch(self, url: str) -> bytes:
        try:
            return await asyncio.to_thread(
                get_bytes, "TMDB", url, timeout=self._timeout
            )
        except RequestFailed as error:
            raise PosterUnavailable(str(error)) from None
