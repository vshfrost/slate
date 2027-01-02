"""Памʼять прочитаних доріжок на AsyncSession того ж unit of work."""

from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.read_files import ReadFile
from domain.releases.file_facts import facts_from_json, facts_to_json
from infrastructure.db.read_files.tables import ReleaseFileRow


class SqlAlchemyReadFilesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, info_hash: str) -> ReadFile | None:
        row = await self._session.get(ReleaseFileRow, info_hash)
        if row is None:
            return None
        return ReadFile(
            facts=facts_from_json(row.file),
            slowness=tuple(row.file.get("slowness") or ()),
        )

    async def remember(self, info_hash: str, file: ReadFile, at: datetime) -> None:
        # Одночасні читання того самого файлу лишають один запис.
        await self._session.execute(
            insert(ReleaseFileRow)
            .values(
                info_hash=info_hash,
                file={**facts_to_json(file.facts), "slowness": list(file.slowness)},
                read_at=at,
            )
            .on_conflict_do_nothing(index_elements=["info_hash"])
        )
        await self._session.flush()
