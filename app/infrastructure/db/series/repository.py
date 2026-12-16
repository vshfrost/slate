"""Список неповних серіалів на AsyncSession того ж unit of work."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.series import SeriesWatch


class SqlAlchemySeriesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, watch: SeriesWatch) -> None:
        return None

    async def get(self, watch_id: UUID) -> SeriesWatch | None:
        return None

    async def all(self) -> Sequence[SeriesWatch]:
        return []

    async def update(self, watch: SeriesWatch) -> None:
        return None

    async def remove(self, watch_id: UUID) -> None:
        return None
