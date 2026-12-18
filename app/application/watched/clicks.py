"""Кнопки під `/watched`: гортання й «📝»."""

from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from application.watched.journal import LogList
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from domain.identity.access import Action
from domain.identity.ids import UserId

_LAST_PAGE = 10_000  # більшу сторінку кнопка не несе


@dataclass(frozen=True, kw_only=True)
class WatchedClicks:
    listing: WatchedList
    notes: WatchedNotes
    journal: LogList

    async def execute(
        self,
        action: Action,
        data: Mapping[str, object],
        *,
        user_id: UserId,
        admin: bool,
    ) -> bool:
        """`False` — дані кнопки хибні."""
        if action is Action.NOTE and "v" in data:
            view_id = _uuid_of(data["v"])
            if view_id is None:
                return False
            await self.notes.ask(user_id, view_id)
            return True
        page, message_id = data.get("p"), data.get("m")
        if type(page) is not int or not 1 <= page <= _LAST_PAGE:
            return False
        if not isinstance(message_id, str) or not message_id.isalnum():
            return False
        group: object = None
        if action is Action.NOTE:
            group = data.get("g")
            if type(group) is not int or group not in (0, 1):
                return False
        if action is Action.LOG:
            await self.journal.turn(page, message_id)
        else:
            await self.listing.turn(
                page,
                message_id,
                admin=admin,
                group=group if isinstance(group, int) else None,
            )
        return True


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None
