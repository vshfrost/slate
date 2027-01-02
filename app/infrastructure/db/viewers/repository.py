"""Акаунти на AsyncSession того ж unit of work."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.viewers import Viewer
from infrastructure.db.viewers.tables import ViewerRow


class SqlAlchemyViewersRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def all(self) -> list[Viewer]:
        rows = await self._session.scalars(
            select(ViewerRow).order_by(ViewerRow.created_at, ViewerRow.name)
        )
        return [Viewer(id=row.id, name=row.name) for row in rows]
