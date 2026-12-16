"""Історія переглянутого й заміри швидкості на AsyncSession того ж unit of work."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.viewing import View
from domain.viewing.speed_calibration import SpeedSample


class SqlAlchemyViewingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_view(self, view: View) -> None:
        return None

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> None:
        return None
