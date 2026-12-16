"""Нотатка до перегляду: наступне повідомлення admin."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.messenger import Messenger
from application.ports.viewing import ViewingUnitOfWork
from domain.identity.user import User


@dataclass(frozen=True, kw_only=True)
class WatchedNotes:
    uow: Callable[[], ViewingUnitOfWork]
    messenger: Messenger
    clock: Clock

    async def take(self, user: User, text: str) -> bool:
        return False
