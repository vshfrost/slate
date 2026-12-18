"""Порт позиції в потоці оновлень каналу чату: з якого оновлення читати далі."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class UpdateOffset:
    next_update_id: int
    saved_at: datetime


class UpdateOffsetRepository(Protocol):
    async def load(self, bot_id: str) -> UpdateOffset | None: ...

    async def save(self, bot_id: str, offset: UpdateOffset) -> None: ...


class UpdateOffsetsUnitOfWork(UnitOfWork, Protocol):
    @property
    def update_offsets(self) -> UpdateOffsetRepository: ...
