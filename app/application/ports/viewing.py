"""Порт історії переглянутого й журналу замірів швидкості."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId
from domain.viewing.speed_calibration import SpeedSample


@dataclass(frozen=True, slots=True, kw_only=True)
class View:
    """Хто, що, в якій якості, з якого трекера й коли поставив на стрім."""

    id: UUID
    user_id: UserId
    title: str
    quality: str
    tracker: str
    info_hash: str
    watched_at: datetime


class ViewingRepository(Protocol):
    async def add_view(self, view: View) -> None:
        """Повторний запис з тим самим id нічого не додає."""
        ...

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> None:
        """Повторний запис з тим самим id нічого не додає."""
        ...


class ViewingUnitOfWork(UnitOfWork, Protocol):
    @property
    def viewing(self) -> ViewingRepository: ...
