"""Список неповних серіалів на AsyncSession того ж unit of work."""

from collections.abc import Sequence
from dataclasses import asdict
from uuid import UUID

from sqlalchemy import ColumnElement, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.series import SeriesWatch
from infrastructure.db.series.tables import SeriesWatchRow


class SqlAlchemySeriesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, watch: SeriesWatch) -> None:
        self._session.add(SeriesWatchRow(**_values(watch)))
        await self._session.flush()

    async def get(self, watch_id: UUID) -> SeriesWatch | None:
        row = await self._session.get(SeriesWatchRow, watch_id)
        return None if row is None else _watch(row)

    async def all(self) -> Sequence[SeriesWatch]:
        return await self._listing(SeriesWatchRow.enabled.is_(True))

    async def everything(self) -> Sequence[SeriesWatch]:
        return await self._listing()

    async def _listing(self, *where: ColumnElement[bool]) -> list[SeriesWatch]:
        rows = await self._session.scalars(
            select(SeriesWatchRow)
            .where(*where)
            .order_by(SeriesWatchRow.name, SeriesWatchRow.season, SeriesWatchRow.id)
        )
        return [_watch(row) for row in rows]

    async def update(self, watch: SeriesWatch) -> None:
        await self._session.execute(
            update(SeriesWatchRow)
            .where(SeriesWatchRow.id == watch.id)
            .values(**_values(watch))
        )

    async def remove(self, watch_id: UUID) -> None:
        await self._session.execute(
            delete(SeriesWatchRow).where(SeriesWatchRow.id == watch_id)
        )


def _values(watch: SeriesWatch) -> dict[str, object]:
    return {**asdict(watch), "fresh": list(watch.fresh)}


def _watch(row: SeriesWatchRow) -> SeriesWatch:
    return SeriesWatch(
        id=row.id,
        info_hash=row.info_hash,
        release_title=row.release_title,
        torrent_url=row.torrent_url,
        name=row.name,
        year=row.year,
        season=row.season,
        have=row.have,
        total=row.total,
        added_at=row.added_at,
        changed_at=row.changed_at,
        fresh=tuple(row.fresh),
        checked_at=row.checked_at,
        dead_at=row.dead_at,
        indexer=row.indexer,
        tmdb_id=row.tmdb_id,
        enabled=row.enabled,
        downloaded=row.downloaded,
        off_reason=row.off_reason,
        question_id=row.question_id,
        answered=row.answered,
    )
