"""Кнопки під результатом пошуку."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TypeGuard
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.ports.messenger import MessageEdit, Messenger, SentMessage
from application.ports.searches import SEARCH_TTL, SearchRecord, SearchUnitOfWork
from application.ports.torrents import TorrentStreamer
from application.search import replies
from application.search.owned import OwnedLookup
from domain.identity.access import Action


@dataclass(frozen=True, kw_only=True)
class SearchClicks:
    uow: Callable[[], SearchUnitOfWork]
    messenger: Messenger
    clock: Clock
    queue: JobQueue
    owned: OwnedLookup
    streamer: TorrentStreamer

    async def execute(self, action: Action, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        search_id = _uuid_of(data.get("search"))
        number = data.get({Action.PAGE: "page", Action.PICK: "n"}.get(action, ""))
        if search_id is None or (action is not Action.WAIT and not _positive(number)):
            return False
        record = await self._fresh(search_id)
        if record is None:
            await self.messenger.send(replies.search_expired())
        elif action is Action.PAGE and _positive(number):
            await self._show(record, min(number, replies.page_count(record)))
        elif action is Action.PICK and _positive(number):
            await self.messenger.send(replies.release_card_later(number))
        else:
            await self.messenger.send(replies.waiting_later())
        return True

    async def _fresh(self, search_id: UUID) -> SearchRecord | None:
        async with self.uow() as tx:
            record = await tx.searches.get(search_id)
        if record is None or self.clock.now() - record.created_at >= SEARCH_TTL:
            return None
        return record

    async def _show(self, record: SearchRecord, page: int) -> None:
        text, buttons = replies.results(record, page)
        await self.messenger.edit(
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
