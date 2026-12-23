"""Нотатка тайтла: одна спільна на тайтл, її правлять з борди й з чату.

Тайтл — запис стіни (`application/board/wall.py`), ключ нотатки — `Entry.key`: `work:<id>` чи, без твору,
`name:<назва>`. Нотатка належить тайтлу, а не записові: нові додавання й перегляди її не міняють.
"""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol
from uuid import UUID

from application.board.wall import BuildWall, Entries, title_id
from application.ports.notes import NotesUnitOfWork, TitleNote
from application.ports.played import Played
from application.ports.wall import WallUnitOfWork
from domain.shared.errors import NotFound
from domain.works.errors import NoteChanged


class NotesWorld(NotesUnitOfWork, WallUnitOfWork, Protocol):
    """Нотатки й стіна в одній транзакції: ключ тайтла визначає стіна."""


@dataclass(frozen=True, kw_only=True)
class TitleNotes:
    uow: Callable[[], NotesWorld]
    wall: BuildWall

    async def read(self, wanted: str) -> TitleNote:
        """Нотатка тайтла; `NotFound`, коли тайтла нема."""
        key = await self.key(wanted)
        async with self.uow() as tx:
            return await tx.notes.get(key)

    async def save(self, wanted: str, text: str, revision: int) -> TitleNote:
        """Записує, лише коли `revision` — та, що людина бачила, інакше `NoteChanged`.

        Порожній текст стирає нотатку. Пробіли по краях не зберігаються.
        """
        key = await self.key(wanted)
        async with self.uow() as tx:
            saved = await tx.notes.put(key, text.strip(), revision=revision)
            if saved is None:
                raise NoteChanged
            await tx.commit()
        return saved

    async def key(self, wanted: str) -> str:
        """Ключ нотатки тайтла за його id на стіні; `NotFound`, коли тайтла нема."""
        try:
            work_id = UUID(wanted)
        except ValueError:
            gathered = await self.wall.gather()
            for entry in gathered.entries:
                if title_id(entry) == wanted:
                    return entry.key
            raise NotFound("Тайтла нема") from None
        async with self.uow() as tx:
            if any(work.id == work_id for work in await tx.wall.works()):
                return f"work:{work_id}"
        raise NotFound("Тайтла нема")


@dataclass(frozen=True, kw_only=True)
class PlayedNotes:
    """Нотатки тайтлів для записів «переглянуто» (чат): ключ тайтла дає стіна, мережі не треба."""

    async def overlay(self, tx: NotesWorld, played: list[Played]) -> list[Played]:
        """Ті самі записи з нотатками їхніх тайтлів."""
        if not played:
            return played
        entries = Entries(await tx.wall.works())
        notes = await tx.notes.all()
        return [replace(p, note=notes.get(_key(entries, p), "")) for p in played]

    async def write(self, tx: NotesWorld, played: Played, text: str) -> None:
        """Нотатка тайтла запису замінюється текстом, без перевірки ревізії."""
        entries = Entries(await tx.wall.works())
        await tx.notes.put(_key(entries, played), text.strip(), revision=None)


def _key(entries: Entries, played: Played) -> str:
    return entries.of(played.work_id, played.title, played.year, release=False).key
