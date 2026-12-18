"""Порт спільної історії переглянутого з Jellyfin: фільм — запис на перегляд, серіал — запис на сезон."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from application.ports.viewing import ViewingUnitOfWork


@dataclass(frozen=True, slots=True, kw_only=True)
class Played:
    """`key` — те, за чим подія впізнається вдруге: фільм і час перегляду, або серіал і сезон."""

    id: UUID
    key: str
    kind: Literal["movie", "season"]
    title: str
    year: int | None
    season: int | None
    last_episode: int | None
    played_at: datetime
    note: str = ""


class PlayedRepository(Protocol):
    async def find(self, key: str) -> Played | None: ...

    async def add(self, played: Played) -> None: ...

    async def update(self, played: Played) -> None: ...

    async def get(self, played_id: UUID) -> Played | None: ...

    async def recent(self, *, limit: int, offset: int) -> list[Played]:
        """Найновіші першими."""
        ...

    async def set_note(self, played_id: UUID, note: str) -> None: ...


class PlayedUnitOfWork(UnitOfWork, Protocol):
    @property
    def played(self) -> PlayedRepository: ...


class WatchedUnitOfWork(PlayedUnitOfWork, ViewingUnitOfWork, Protocol):
    """Історія переглянутого й очікування нотатки."""
