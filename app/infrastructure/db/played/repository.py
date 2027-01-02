"""Історія переглянутого з Jellyfin на AsyncSession того ж unit of work."""

from dataclasses import asdict
from datetime import datetime
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.played import Play, Played
from domain.identity.ids import UserId
from domain.identity.viewer import SHARED_VIEWER_ID
from infrastructure.db.played.tables import PlayedRow, PlayedVersionRow


class SqlAlchemyPlayedRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, key: str) -> Played | None:
        row = await self._session.scalar(select(PlayedRow).where(PlayedRow.key == key))
        return None if row is None else _played(row)

    async def add(self, played: Played) -> None:
        self._session.add(PlayedRow(**_values(played), viewer_id=SHARED_VIEWER_ID))
        await self._session.flush()

    async def update(self, played: Played) -> None:
        await self._session.execute(
            update(PlayedRow).where(PlayedRow.id == played.id).values(**_values(played))
        )

    async def has_play(
        self, played_id: UUID, *, episode: int | None, at: datetime
    ) -> bool:
        found = await self._session.scalar(
            select(PlayedVersionRow.id).where(
                PlayedVersionRow.played_id == played_id,
                PlayedVersionRow.episode == (episode or 0),
                PlayedVersionRow.played_at == at,
            )
        )
        return found is not None

    async def add_play(self, play: Play) -> None:
        version = play.version
        self._session.add(
            PlayedVersionRow(
                id=play.id,
                played_id=play.played_id,
                episode=play.episode or 0,
                played_at=play.played_at,
                info_hash=None if version is None else version.info_hash,
                quality=None if version is None else version.quality,
                title=None if version is None else version.title,
                downloaded=None if version is None else version.downloaded,
                viewer_id=SHARED_VIEWER_ID,
            )
        )
        await self._session.flush()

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

    async def without_work(self) -> list[Played]:
        rows = await self._session.scalars(
            select(PlayedRow).where(PlayedRow.work_id.is_(None))
        )
        return [_played(row) for row in rows]

    async def set_work(self, played_id: UUID, work_id: UUID) -> None:
        await self._session.execute(
            update(PlayedRow).where(PlayedRow.id == played_id).values(work_id=work_id)
        )


def _values(played: Played) -> dict[str, object]:
    """Без нотатки: вона належить тайтлу (`title_notes`), стара колонка `played.note` не чіпається."""
    values = asdict(played)
    del values["note"]
    added_by = None if played.added_by is None else played.added_by.value
    return {**values, "added_by": added_by}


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
        added_by=None if row.added_by is None else UserId(row.added_by),
        work_id=row.work_id,
    )
