"""Нотатки тайтлів на AsyncSession того ж unit of work."""

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.notes import TitleNote


class SqlAlchemyNotesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, key: str) -> TitleNote:
        raise NotImplementedError

    async def all(self) -> dict[str, str]:
        raise NotImplementedError

    async def put(
        self, key: str, text: str, *, revision: int | None
    ) -> TitleNote | None:
        raise NotImplementedError

    async def fold(self, keys: Sequence[str], into: str) -> None:
        raise NotImplementedError
