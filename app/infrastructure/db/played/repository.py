"""Історія переглянутого з Jellyfin на AsyncSession того ж unit of work."""

from dataclasses import asdict
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.played import Played
from infrastructure.db.played.tables import PlayedRow


class SqlAlchemyPlayedRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, key: str) -> Played | None:
        row = await self._session.scalar(select(PlayedRow).where(PlayedRow.key == key))
        return None if row is None else _played(row)

    async def add(self, played: Played) -> None:
        self._session.add(PlayedRow(**asdict(played)))
        await self._session.flush()

    async def update(self, played: Played) -> None:
        await self._session.execute(
            update(PlayedRow).where(PlayedRow.id == played.id).values(**asdict(played))
        )

    async def get(self, played_id: UUID) -> Played | None:
        row = await self._session.get(PlayedRow, played_id)
        return None if row is None else _played(row)

    async def recent(self, *, limit: int, offset: int) -> list[Played]:
        rows = await self._session.scalars(
            select(PlayedRow)
            .order_by(PlayedRow.played_at.desc(), PlayedRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [_played(row) for row in rows]

    async def set_note(self, played_id: UUID, note: str) -> None:
        await self._session.execute(
            update(PlayedRow).where(PlayedRow.id == played_id).values(note=note)
        )


def _played(row: PlayedRow) -> Played:
    return Played(
        id=row.id,
        key=row.key,
        kind=cast(Literal["movie", "season"], row.kind),
        title=row.title,
        year=row.year,
        season=row.season,
        last_episode=row.last_episode,
        played_at=row.played_at,
        note=row.note,
    )
