"""Памʼять прочитаних доріжок на AsyncSession того ж unit of work."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.read_files import ReadFile


class SqlAlchemyReadFilesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, info_hash: str) -> ReadFile | None:
        raise NotImplementedError

    async def remember(self, info_hash: str, file: ReadFile, at: datetime) -> None:
        raise NotImplementedError
