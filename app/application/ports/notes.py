"""Порт нотаток тайтлів: одна спільна нотатка на тайтл, ключ — ключ запису стіни (`Entry.key`)."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from application.ports.unit_of_work import UnitOfWork


@dataclass(frozen=True, slots=True)
class TitleNote:
    """`revision` росте з кожною правкою; 0 — нотатку ще не писали."""

    text: str = ""
    revision: int = 0


class NotesRepository(Protocol):
    async def get(self, key: str) -> TitleNote: ...

    async def all(self) -> dict[str, str]:
        """Непорожні нотатки: ключ → текст."""
        ...

    async def put(
        self, key: str, text: str, *, revision: int | None
    ) -> TitleNote | None:
        """Записує текст. `revision` — те, що бачила людина: інакше `None`, якщо нотатку вже змінили.

        `revision=None` — записати безумовно.
        """
        ...

    async def fold(self, keys: Sequence[str], into: str) -> None:
        """Нотатки `keys` дописуються до нотатки `into` (від старішої до новішої) й зникають."""
        ...


class NotesUnitOfWork(UnitOfWork, Protocol):
    @property
    def notes(self) -> NotesRepository: ...
