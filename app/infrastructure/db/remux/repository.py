"""Стан ремуксу торентів на AsyncSession того ж unit of work."""

from collections.abc import Collection

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.remux import Remux
from domain.releases.remux import RemuxState
from infrastructure.db.remux.tables import RemuxRow


class SqlAlchemyRemuxRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, info_hash: str) -> Remux | None:
        return (await self.of([info_hash])).get(info_hash)

    async def save(self, remux: Remux) -> None:
        values = {
            "state": remux.state.value,
            "note": remux.note,
            "attempts": remux.attempts,
            "told": remux.told,
        }
        await self._session.execute(
            insert(RemuxRow)
            .values(info_hash=remux.info_hash, **values)
            .on_conflict_do_update(index_elements=[RemuxRow.info_hash], set_=values)
        )

    async def of(self, info_hashes: Collection[str]) -> dict[str, Remux]:
        rows = await self._session.scalars(
            select(RemuxRow).where(RemuxRow.info_hash.in_(info_hashes))
        )
        return {
            row.info_hash: Remux(
                info_hash=row.info_hash,
                state=RemuxState(row.state),
                note=row.note,
                attempts=row.attempts,
                told=row.told,
            )
            for row in rows
        }
