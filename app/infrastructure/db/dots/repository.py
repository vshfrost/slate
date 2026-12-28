"""Крапки постерів на AsyncSession того ж unit of work."""

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.dots import DotRecord
from infrastructure.db.dots.tables import PosterDotRow, PosterDotStartRow


class SqlAlchemyDotRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def start(self, at: datetime) -> datetime:
        await self._session.execute(
            insert(PosterDotStartRow)
            .values(id=1, started_at=at)
            .on_conflict_do_nothing(index_elements=[PosterDotStartRow.id])
        )
        started: datetime = (
            await self._session.execute(select(PosterDotStartRow.started_at))
        ).scalar_one()
        return started

    async def all(self) -> list[DotRecord]:
        rows = await self._session.scalars(select(PosterDotRow))
        return [
            DotRecord(
                item_id=row.item_id,
                original=row.original,
                original_type=row.original_type,
                dotted_sha=row.dotted_sha,
                dotted_tag=row.dotted_tag,
                image=row.image,
            )
            for row in rows
        ]

    async def save(self, record: DotRecord) -> None:
        values = {
            "original": record.original,
            "original_type": record.original_type,
            "dotted_sha": record.dotted_sha,
            "dotted_tag": record.dotted_tag,
        }
        await self._session.execute(
            insert(PosterDotRow)
            .values(item_id=record.item_id, image=record.image, **values)
            .on_conflict_do_update(
                index_elements=[PosterDotRow.item_id, PosterDotRow.image], set_=values
            )
        )

    async def delete(self, item_id: str, image: str = "Primary") -> None:
        await self._session.execute(
            delete(PosterDotRow).where(
                PosterDotRow.item_id == item_id, PosterDotRow.image == image
            )
        )
