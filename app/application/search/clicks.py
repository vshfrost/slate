"""Кнопки під результатом пошуку."""

from collections.abc import Callable, Mapping
from typing import TypeGuard
from uuid import UUID

from application.ports.clock import Clock
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.searches import SEARCH_TTL, SearchRecord, SearchUnitOfWork
from application.search import replies
from domain.identity.access import Action


class SearchClicks:
    def __init__(
        self,
        *,
        uow: Callable[[], SearchUnitOfWork],
        messenger: Messenger,
        clock: Clock,
    ) -> None:
        self._uow = uow
        self._messenger = messenger
        self._clock = clock

    async def execute(self, action: Action, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        search_id = _uuid_of(data.get("search"))
        number = data.get({Action.PAGE: "page", Action.PICK: "n"}.get(action, ""))
        if search_id is None or (action is not Action.WAIT and not _positive(number)):
            return False
        record = await self._fresh(search_id)
        if record is None:
            await self._messenger.send(replies.search_expired())
        elif action is Action.PAGE and _positive(number):
            await self._show(record, min(number, replies.page_count(record)))
        elif action is Action.PICK and _positive(number):
            await self._messenger.send(replies.release_card_later(number))
        else:
            await self._messenger.send(replies.waiting_later())
        return True

    async def _fresh(self, search_id: UUID) -> SearchRecord | None:
        async with self._uow() as tx:
            record = await tx.searches.get(search_id)
        if record is None or self._clock.now() - record.created_at >= SEARCH_TTL:
            return None
        return record

    async def _show(self, record: SearchRecord, page: int) -> None:
        text, buttons = replies.results(record, page)
        await self._messenger.edit(
            SentMessage(record.message_id), MessageEdit(text=text, buttons=buttons)
        )


def _positive(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
