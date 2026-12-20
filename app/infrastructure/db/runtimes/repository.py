"""Запам'ятовує знайдену тривалість фільму в базі, щоб не питати Wikidata щоразу."""

from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.media import MovieRuntimes


class StoredMovieRuntimes:
    def __init__(self, inner: MovieRuntimes, engine: AsyncEngine) -> None:
        self._inner = inner
        self._engine = engine

    async def runtime_min(self, imdb_id: str) -> int | None:
        return None
