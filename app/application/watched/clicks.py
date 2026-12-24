"""Кнопки під `/watched`: гортання й «📝»."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from application.watched.journal import LogList
from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from domain.identity.access import Action
from domain.identity.ids import UserId

_LAST_PAGE = 10_000  # більшу сторінку кнопка не несе
# Id повідомлення дає адаптер Telegram (`token_urlsafe`): у ньому бувають «-» і «_».
_MESSAGE_ID = re.compile(r"[A-Za-z0-9_-]+")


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
    ) -> bool:
        """`False` — дані кнопки хибні."""
        if action is Action.NOTE and "v" in data:
            view_id = _uuid_of(data["v"])
            if view_id is None:
                return False
            await self.notes.ask(user_id, view_id)
            return True
        position = _position(data)
        if position is None:
            return False
        page, message_id = position
        if action is Action.LOG:
            return await self._log(data, page, message_id)
        group: object = None
        if action is Action.NOTE:
            group = data.get("g")
            if type(group) is not int or group not in (0, 1):
                return False
        await self.listing.turn(
            page,
            message_id,
            group=group if isinstance(group, int) else None,
        )
        return True

    async def _log(
        self, data: Mapping[str, object], page: int, message_id: str
    ) -> bool:
        """Кнопки `/log`: сторінка, десяток номерів чи картка запису."""
        if "v" in data:
            view_id = _uuid_of(data["v"])
            if view_id is None:
                return False
            await self.journal.open(view_id, page, message_id)
            return True
        group = data.get("g")
        if "g" in data and (type(group) is not int or group not in (0, 1)):
            return False
        await self.journal.turn(
            page, message_id, group=group if isinstance(group, int) else None
        )
        return True


def _position(data: Mapping[str, object]) -> tuple[int, str] | None:
    """Сторінка й повідомлення, яке правимо."""
    page, message_id = data.get("p"), data.get("m")
    if type(page) is not int or not 1 <= page <= _LAST_PAGE:
        return None
    if not isinstance(message_id, str) or not _MESSAGE_ID.fullmatch(message_id):
        return None
    return page, message_id


def _uuid_of(value: object) -> UUID | None:
    if not isinstance(value, str):
        return None
    try:
        return UUID(value)
    except ValueError:
        return None
