"""Твори журналу на AsyncSession того ж unit of work."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from domain.works.work import Work


class SqlAlchemyWorksRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, work_id: UUID) -> Work | None:
        raise NotImplementedError

    async def by_tmdb(self, kind: str, tmdb_id: int) -> Work | None:
        raise NotImplementedError

    async def of_kind(self, kind: str) -> list[Work]:
        raise NotImplementedError

    async def add(self, work: Work) -> None:
        raise NotImplementedError

    async def update(self, work: Work) -> None:
        raise NotImplementedError

    async def merge(self, *, keep: UUID, drop: UUID) -> None:
        raise NotImplementedError

    async def save_poster(self, work_id: UUID, full: bytes, small: bytes) -> None:
        raise NotImplementedError

    async def poster(self, work_id: UUID, *, small: bool) -> bytes | None:
        raise NotImplementedError

    async def listing(self) -> list[Work]:
        raise NotImplementedError

    async def of_view(self, view_id: UUID) -> Work | None:
        raise NotImplementedError

    async def of_played(self, played_id: UUID) -> Work | None:
        raise NotImplementedError
