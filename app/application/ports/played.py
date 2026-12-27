"""Порт спільної історії переглянутого з Jellyfin: фільм — запис на перегляд, серіал — запис на сезон."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from application.ports.viewing import PlayedVersion, ViewingUnitOfWork
from domain.identity.ids import UserId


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
    note: str = ""  # нотатка тайтла; не зберігається в записі, її підставляє `PlayedNotes.overlay`
    added_by: UserId | None = None  # хто додав роздачу; None — невідомо
    work_id: UUID | None = None  # твір додавання; None — невідомо


@dataclass(frozen=True, slots=True, kw_only=True)
class Play:
    """Один перегляд (фільм чи серія) і роздача, яку дивилися; `version` `None` — невідомо."""

    id: UUID
    played_id: UUID
    episode: int | None  # серія серіалу; None — фільм
    played_at: datetime
    version: PlayedVersion | None


class PlayedRepository(Protocol):
    async def find(self, key: str) -> Played | None: ...

    async def add(self, played: Played) -> None: ...

    async def update(self, played: Played) -> None: ...

    async def has_play(
        self, played_id: UUID, *, episode: int | None, at: datetime
    ) -> bool:
        """Такий перегляд уже записано: повтор тієї самої події."""
        ...

    async def add_play(self, play: Play) -> None: ...

    async def get(self, played_id: UUID) -> Played | None: ...

    async def recent(self, *, limit: int, offset: int) -> list[Played]:
        """Найновіші першими."""
        ...

    async def without_work(self) -> list[Played]:
        """Записи, що ще не належать твору."""
        ...

    async def set_work(self, played_id: UUID, work_id: UUID) -> None: ...


class PlayedUnitOfWork(UnitOfWork, Protocol):
    @property
    def played(self) -> PlayedRepository: ...


class WatchedUnitOfWork(PlayedUnitOfWork, ViewingUnitOfWork, Protocol):
    """Історія переглянутого й журнал додавань."""
