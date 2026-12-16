"""Лист очікування на AsyncSession того ж unit of work."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.waitlist import WaitEntry


class SqlAlchemyWaitlistRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, entry: WaitEntry) -> bool:
        return False

    async def get(
        self, entry_id: UUID, *, for_update: bool = False
    ) -> WaitEntry | None:
        return None

    async def all(self) -> list[WaitEntry]:
        return []

    async def save(self, entry: WaitEntry) -> None:
        return None

    async def remove(self, entry_id: UUID) -> None:
        return None
