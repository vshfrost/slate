"""Читання довідника жанрів і звʼязків твору з жанрами просто з бази: для перевірок BDD."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


async def _require_tables(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        for table in ("genres", "work_genres"):
            found = await conn.scalar(
                text("SELECT to_regclass(:t)::text"), {"t": table}
            )
            assert found, f"таблиці {table} нема"


async def catalog_names(engine: AsyncEngine) -> list[str]:
    """Усі точні жанри довідника за абеткою."""
    await _require_tables(engine)
    async with engine.connect() as conn:
        rows = await conn.execute(text("SELECT name FROM genres ORDER BY name"))
        return [name for (name,) in rows]


async def linked_names(engine: AsyncEngine, title: str) -> list[str]:
    """Точні жанри, з якими повʼязаний твір, за абеткою."""
    await _require_tables(engine)
    async with engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT g.name FROM work_genres l "
                "JOIN genres g ON g.id = l.genre_id "
                "JOIN works w ON w.id = l.work_id "
                "WHERE w.title = :title ORDER BY g.name"
            ),
            {"title": title},
        )
        return [name for (name,) in rows]


async def link_count(engine: AsyncEngine) -> int:
    await _require_tables(engine)
    async with engine.connect() as conn:
        return int(await conn.scalar(text("SELECT count(*) FROM work_genres")) or 0)


async def works_with_genres(engine: AsyncEngine) -> int:
    await _require_tables(engine)
    async with engine.connect() as conn:
        return int(
            await conn.scalar(text("SELECT count(DISTINCT work_id) FROM work_genres"))
            or 0
        )
