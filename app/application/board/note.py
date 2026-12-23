"""Нотатка тайтла: одна спільна на тайтл, її правлять з борди й з чату."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from application.board.wall import BuildWall
from application.ports.notes import NotesUnitOfWork, TitleNote
from application.ports.played import Played
from application.ports.wall import WallUnitOfWork


class NotesWorld(NotesUnitOfWork, WallUnitOfWork, Protocol):
    """Нотатки й стіна в одній транзакції: ключ тайтла визначає стіна."""


@dataclass(frozen=True, kw_only=True)
class TitleNotes:
    uow: Callable[[], NotesWorld]
    wall: BuildWall

    async def read(self, title_id: str) -> TitleNote:
        """Нотатка тайтла; `NotFound`, коли тайтла нема."""
        raise NotImplementedError

    async def save(self, title_id: str, text: str, revision: int) -> TitleNote:
        """Записує, лише коли `revision` — та, що людина бачила, інакше `NoteChanged`. Порожній текст стирає."""
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class PlayedNotes:
    """Нотатки тайтлів для записів «переглянуто» (чат): ключ тайтла дає стіна, мережі не треба."""

    async def overlay(self, tx: NotesWorld, played: list[Played]) -> list[Played]:
        """Ті самі записи з нотатками їхніх тайтлів."""
        raise NotImplementedError

    async def write(self, tx: NotesWorld, played: Played, text: str) -> None:
        """Нотатка тайтла запису замінюється текстом, без перевірки ревізії."""
        raise NotImplementedError
