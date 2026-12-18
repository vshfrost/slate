"""Історія переглянутого й заміри швидкості на AsyncSession того ж unit of work."""

from collections.abc import Collection
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.viewing import HistoryEntry, JournalEntry, View
from domain.identity.ids import UserId
from domain.viewing.speed_calibration import SpeedSample
from infrastructure.db.identity.tables import TelegramUserRow, UserRow
from infrastructure.db.viewing.tables import NotePromptRow, SpeedSampleRow, ViewRow


class SqlAlchemyViewingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_view(self, view: View) -> bool:
        added = await self._session.execute(
            insert(ViewRow)
            .values(
                id=view.id,
                user_id=view.user_id.value,
                title=view.title,
                quality=view.quality,
                tracker=view.tracker,
                info_hash=view.info_hash,
                watched_at=view.watched_at,
                downloaded=view.downloaded,
                size=view.size,
                note=view.note,
            )
            .on_conflict_do_nothing()
            .returning(ViewRow.id)
        )
        return added.first() is not None

    async def recent(self, *, limit: int, offset: int) -> list[HistoryEntry]:
        rows = await self._session.execute(
            select(ViewRow, TelegramUserRow.name, UserRow.role)
            .outerjoin(UserRow, UserRow.id == ViewRow.user_id)
            .outerjoin(TelegramUserRow, TelegramUserRow.user_id == ViewRow.user_id)
            .order_by(ViewRow.watched_at.desc(), ViewRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [
            HistoryEntry(
                id=view.id,
                title=view.title,
                quality=view.quality,
                watched_at=view.watched_at,
                who=name or "",
                role=role or "",
                note=view.note,
            )
            for view, name, role in rows
        ]

    async def journal(self, *, limit: int, offset: int) -> list[JournalEntry]:
        rows = await self._session.execute(
            select(ViewRow, TelegramUserRow.name, UserRow.role)
            .outerjoin(UserRow, UserRow.id == ViewRow.user_id)
            .outerjoin(TelegramUserRow, TelegramUserRow.user_id == ViewRow.user_id)
            .order_by(ViewRow.watched_at.desc(), ViewRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [
            JournalEntry(
                title=view.title,
                quality=view.quality,
                downloaded=view.downloaded,
                watched_at=view.watched_at,
                who=name or "",
                role=role or "",
            )
            for view, name, role in rows
        ]

    async def title_of(self, view_id: UUID) -> str | None:
        return await self._session.scalar(
            select(ViewRow.title).where(ViewRow.id == view_id)
        )

    async def set_note(self, view_id: UUID, note: str) -> None:
        await self._session.execute(
            update(ViewRow).where(ViewRow.id == view_id).values(note=note)
        )

    async def await_note(
        self, user_id: UserId, view_id: UUID, asked_at: datetime
    ) -> None:
        values = {"view_id": view_id, "asked_at": asked_at}
        await self._session.execute(
            insert(NotePromptRow)
            .values(user_id=user_id.value, **values)
            .on_conflict_do_update(index_elements=["user_id"], set_=values)
        )

    async def take_awaited_note(self, user_id: UserId) -> tuple[UUID, datetime] | None:
        rows = await self._session.execute(
            delete(NotePromptRow)
            .where(NotePromptRow.user_id == user_id.value)
            .returning(NotePromptRow.view_id, NotePromptRow.asked_at)
        )
        row = rows.first()
        return None if row is None else (row.view_id, row.asked_at)

    async def downloaded_sizes(self, info_hashes: Collection[str]) -> dict[str, int]:
        rows = await self._session.execute(
            select(ViewRow.info_hash, func.max(ViewRow.size).label("size"))
            .where(ViewRow.downloaded, ViewRow.info_hash.in_(info_hashes))
            .group_by(ViewRow.info_hash)
        )
        return {row.info_hash: row.size for row in rows}

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> bool:
        added = await self._session.execute(
            insert(SpeedSampleRow)
            .values(
                id=sample_id,
                tracker=sample.tracker,
                seeders=sample.seeders,
                leechers=sample.leechers,
                mbps=sample.mbps,
                measured_at=measured_at,
            )
            .on_conflict_do_nothing()
            .returning(SpeedSampleRow.id)
        )
        return added.first() is not None
