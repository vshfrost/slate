"""Сховище повідомлень бота на AsyncSession того ж unit of work."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.chat_messages.tables import ChatMessageRow

# Стільки повідомлення можна правити, а його кнопки натискати (як у notificator).
CHAT_MESSAGE_TTL = timedelta(days=30)


class SqlAlchemyChatMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
        self,
        key: str,
        *,
        created_at: datetime,
        state: Mapping[str, Any],
        buttons: Mapping[str, Mapping[str, str | int]],
    ) -> None:
        await self._session.execute(
            delete(ChatMessageRow).where(
                ChatMessageRow.created_at <= created_at - CHAT_MESSAGE_TTL
            )
        )
        row = insert(ChatMessageRow).values(
            key=key,
            created_at=created_at,
            state=dict(state),
            buttons={data: dict(value) for data, value in buttons.items()},
        )
        await self._session.execute(
            row.on_conflict_do_update(
                index_elements=[ChatMessageRow.key],
                # `||` у самій базі: паралельна правка не загубить чужі кнопки.
                set_={
                    "state": row.excluded.state,
                    "buttons": ChatMessageRow.buttons.concat(row.excluded.buttons),
                },
            )
        )

    async def state(self, key: str) -> Mapping[str, Any] | None:
        return await self._session.scalar(
            select(ChatMessageRow.state).where(ChatMessageRow.key == key)
        )

    async def button_data(
        self, callback_data: str, *, now: datetime | None = None
    ) -> Mapping[str, str | int] | None:
        query = select(ChatMessageRow.buttons).where(
            ChatMessageRow.key == callback_data.partition(".")[0]
        )
        if now is not None:
            query = query.where(ChatMessageRow.created_at > now - CHAT_MESSAGE_TTL)
        buttons = await self._session.scalar(query)
        return None if buttons is None else buttons.get(callback_data)
