"""Автор дії з борди: у slate кожна дія має автора-людину, а за бордою може стояти будь-хто."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from application.ports.ids import IdGenerator
from application.ports.users import IdentityUnitOfWork
from domain.identity.role import Role
from domain.identity.user import User

BOARD_CHAT_USER_ID = "board"
BOARD_NAME = "Веб-борда"


@dataclass(frozen=True, kw_only=True)
class BoardAuthor:
    uow: Callable[[], IdentityUnitOfWork]
    ids: IdGenerator
    # `SLATE_BOOTSTRAP_USERS`: перша в списку людина — автор.
    bootstrap: Sequence[tuple[str, Role]] = ()

    async def resolve(self) -> User:
        raise NotImplementedError
