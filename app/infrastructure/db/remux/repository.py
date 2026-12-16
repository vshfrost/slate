"""Стан ремуксу торентів на AsyncSession того ж unit of work."""

from collections.abc import Collection

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.remux import Remux


class SqlAlchemyRemuxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, info_hash: str) -> Remux | None:
        return None

    async def save(self, remux: Remux) -> None:
        return None

    async def of(self, info_hashes: Collection[str]) -> dict[str, Remux]:
        return {}
