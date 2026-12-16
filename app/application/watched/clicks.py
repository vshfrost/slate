"""Кнопки під `/watched`."""

from collections.abc import Mapping
from dataclasses import dataclass

from application.watched.notes import WatchedNotes
from application.watched.show import WatchedList
from domain.identity.access import Action
from domain.identity.user import User


@dataclass(frozen=True, kw_only=True)
class WatchedClicks:
    listing: WatchedList
    notes: WatchedNotes

    async def execute(
        self, action: Action, data: Mapping[str, object], user: User
    ) -> bool:
        """`False` — дані кнопки хибні."""
        return False
