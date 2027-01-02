"""Порт акаунтів: чиї це перегляди. Поки акаунт один, «Спільний»."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class Viewer:
    id: UUID
    name: str


class ViewersRepository(Protocol):
    async def all(self) -> list[Viewer]:
        """Старіші першими."""
        ...


class ViewersUnitOfWork(UnitOfWork, Protocol):
    @property
    def viewers(self) -> ViewersRepository: ...
