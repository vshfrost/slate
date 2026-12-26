"""Сховище результатів пошуку на AsyncSession того ж unit of work."""

from uuid import UUID

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.searches import SEARCH_TTL, SearchRecord
from infrastructure.db.search.codec import RecordHead, record_data, restore_record
from infrastructure.db.search.tables import SearchResultRow


class SqlAlchemySearchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, record: SearchRecord) -> None:
        await self._session.execute(
            delete(SearchResultRow).where(
                SearchResultRow.created_at <= record.created_at - SEARCH_TTL
            )
        )
        await self._session.merge(
            SearchResultRow(
                id=record.id,
                created_at=record.created_at,
                query=record.query,
                message_id=record.message_id,
                user_id=None if record.user_id is None else record.user_id.value,
                data=record_data(record),
            )
        )
        await self._session.flush()

    async def get(
        self, search_id: UUID, *, for_update: bool = False
    ) -> SearchRecord | None:
        row = await self._session.get(
            SearchResultRow, search_id, with_for_update=for_update or None
        )
        if row is None:
            return None
        head = RecordHead(
            row.id, row.query, row.created_at, row.message_id, row.user_id
        )
        return restore_record(head, row.data)

    async def lock_reuse(self, reuse_key: str) -> None:
        await self._session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": reuse_key}
        )

    async def reusable(self, reuse_key: str, *, exclude: UUID) -> list[SearchRecord]:
        rows = await self._session.scalars(
            select(SearchResultRow)
            .where(
                SearchResultRow.data["reuse_key"].astext == reuse_key,
                SearchResultRow.id != exclude,
            )
            .order_by(SearchResultRow.created_at.desc())
        )
        return [
            restore_record(
                RecordHead(
                    row.id, row.query, row.created_at, row.message_id, row.user_id
                ),
                row.data,
            )
            for row in rows
        ]
