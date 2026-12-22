"""Сховище подій борди на AsyncSession того ж unit of work."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from application.ports.board import BoardEvent, Delivery
from application.ports.messenger import MessageEdit
from domain.identity.channel import Channel


class SqlAlchemyBoardRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, event: BoardEvent, *, channels: Sequence[Channel]) -> None:
        raise NotImplementedError

    async def get(self, event_id: UUID) -> BoardEvent | None:
        raise NotImplementedError

    async def edit(self, event_id: UUID, change: MessageEdit) -> BoardEvent | None:
        raise NotImplementedError

    async def recent(self, *, limit: int) -> list[BoardEvent]:
        raise NotImplementedError

    async def delivery(
        self, event_id: UUID, channel: Channel, *, for_update: bool = False
    ) -> Delivery | None:
        raise NotImplementedError

    async def mark_delivered(
        self, event_id: UUID, channel: Channel, *, sent_id: str, version: int
    ) -> None:
        raise NotImplementedError
