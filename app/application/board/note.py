"""Нотатка тайтла: одна спільна на тайтл, її правлять з борди й з чату."""

from collections.abc import Callable
from dataclasses import dataclass

from application.board.wall import BuildWall
from application.ports.notes import TitleNote
from application.ports.played import Played
from application.ports.wall import WallUnitOfWork


@dataclass(frozen=True, kw_only=True)
class TitleNotes:
    uow: Callable[[], WallUnitOfWork]
    wall: BuildWall

    async def read(self, title_id: str) -> TitleNote:
        """Нотатка тайтла; `NotFound`, коли тайтла нема."""
        raise NotImplementedError

    async def save(self, title_id: str, text: str, revision: int) -> TitleNote:
        """Записує, лише коли `revision` — та, що людина бачила, інакше `NoteChanged`. Порожній текст стирає."""
        raise NotImplementedError


async def overlay_notes(tx: WallUnitOfWork, played: list[Played]) -> list[Played]:
    """Ті самі записи «переглянуто» з нотатками їхніх тайтлів."""
    raise NotImplementedError


async def write_played_note(tx: WallUnitOfWork, played: Played, text: str) -> None:
    """Нотатка тайтла запису замінюється текстом, без перевірки ревізії."""
    raise NotImplementedError
