"""Читання стіни борди на AsyncSession того ж unit of work: лише потрібні колонки, без копій постерів."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.wall import WallAddition, WallPlayed, WallWork
from infrastructure.db.played.tables import PlayedRow
from infrastructure.db.viewing.tables import ViewRow
from infrastructure.db.works.tables import WorkRow


class SqlAlchemyWallRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def works(self) -> list[WallWork]:
        rows = await self._session.execute(
            select(
                WorkRow.id,
                WorkRow.title,
                WorkRow.other_title,
                WorkRow.year,
                WorkRow.poster.is_not(None),
            )
        )
        return [
            WallWork(
                id=row[0],
                title=row[1],
                other_title=row[2],
                year=row[3],
                has_poster=bool(row[4]),
            )
            for row in rows
        ]

    async def additions(self) -> list[WallAddition]:
        rows = await self._session.execute(
            select(
                ViewRow.work_id, ViewRow.title, ViewRow.info_hash, ViewRow.watched_at
            )
        )
        return [
            WallAddition(
                work_id=row[0], title=row[1], info_hash=row[2], added_at=row[3]
            )
            for row in rows
        ]

    async def played(self) -> list[WallPlayed]:
        rows = await self._session.execute(
            select(
                PlayedRow.work_id, PlayedRow.title, PlayedRow.year, PlayedRow.played_at
            )
        )
        return [
            WallPlayed(work_id=row[0], title=row[1], year=row[2], played_at=row[3])
            for row in rows
        ]
