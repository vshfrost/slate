"""Історія переглянутого й заміри швидкості на AsyncSession того ж unit of work."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.viewing import View
from domain.viewing.speed_calibration import SpeedSample
from infrastructure.db.viewing.tables import SpeedSampleRow, ViewRow


class SqlAlchemyViewingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_view(self, view: View) -> None:
        await self._session.execute(
            insert(ViewRow)
            .values(
                id=view.id,
                user_id=view.user_id.value,
                title=view.title,
                quality=view.quality,
                tracker=view.tracker,
                info_hash=view.info_hash,
                watched_at=view.watched_at,
                downloaded=view.downloaded,
                size=view.size,
            )
            .on_conflict_do_nothing()
        )

    async def downloaded_sizes(self, info_hashes: Collection[str]) -> dict[str, int]:
        rows = await self._session.execute(
            select(ViewRow.info_hash, func.max(ViewRow.size).label("size"))
            .where(ViewRow.downloaded, ViewRow.info_hash.in_(info_hashes))
            .group_by(ViewRow.info_hash)
        )
        return {row.info_hash: row.size for row in rows}

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> None:
        await self._session.execute(
            insert(SpeedSampleRow)
            .values(
                id=sample_id,
                tracker=sample.tracker,
                seeders=sample.seeders,
                leechers=sample.leechers,
                mbps=sample.mbps,
                measured_at=measured_at,
            )
            .on_conflict_do_nothing()
        )
