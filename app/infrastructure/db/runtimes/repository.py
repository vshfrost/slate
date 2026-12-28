"""Запам'ятовує знайдену тривалість фільму в базі, щоб не питати Wikidata щоразу."""

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.media import MovieRuntimes
from infrastructure.db.runtimes.tables import MovieRuntimeRow


class StoredMovieRuntimes:
    """Зберігається лише знайдене: збій чи «не знаю» Wikidata нічого не пише, наступний пошук питає знову."""

    def __init__(self, inner: MovieRuntimes, engine: AsyncEngine) -> None:
        self._inner = inner
        self._engine = engine

    async def original_language(self, imdb_id: str) -> str | None:
        return await self._inner.original_language(imdb_id)

    async def genres(self, imdb_id: str) -> list[str] | None:
        return await self._inner.genres(imdb_id)

    async def card_facts(self, imdb_id: str) -> tuple[list[str] | None, int | None]:
        return await self._inner.card_facts(imdb_id)

    async def runtime_min(self, imdb_id: str) -> int | None:
        async with self._engine.connect() as conn:
            stored = await conn.scalar(
                select(MovieRuntimeRow.minutes).where(
                    MovieRuntimeRow.imdb_id == imdb_id
                )
            )
        if stored is not None:
            return stored
        found = await self._inner.runtime_min(imdb_id)
        if found is not None:
            async with self._engine.begin() as conn:
                await conn.execute(
                    insert(MovieRuntimeRow)
                    .values(imdb_id=imdb_id, minutes=found)
                    .on_conflict_do_nothing()
                )
        return found
