"""Позиція в getUpdates на AsyncSession того ж unit of work."""

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.chat_updates import UpdateOffset
from infrastructure.db.telegram_updates.tables import TelegramOffsetRow


class SqlAlchemyUpdateOffsetRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def load(self, bot_id: str) -> UpdateOffset | None:
        row = await self._session.get(TelegramOffsetRow, bot_id)
        return None if row is None else UpdateOffset(row.next_update_id, row.saved_at)

    async def save(self, bot_id: str, offset: UpdateOffset) -> None:
        row = insert(TelegramOffsetRow).values(
            bot_id=bot_id,
            next_update_id=offset.next_update_id,
            saved_at=offset.saved_at,
        )
        await self._session.execute(
            row.on_conflict_do_update(
                index_elements=[TelegramOffsetRow.bot_id],
                set_={
                    "next_update_id": row.excluded.next_update_id,
                    "saved_at": row.excluded.saved_at,
                },
            )
        )
