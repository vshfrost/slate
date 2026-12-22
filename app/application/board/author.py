"""Автор дії з борди: у slate кожна дія має автора-людину, а за бордою може стояти будь-хто.

Автор — перша людина у списку користувачів: перша в `SLATE_BOOTSTRAP_USERS`, інакше перший admin у базі.
Людей ще нема (slate без Telegram) — автор «Веб-борда»: користувач з роллю admin, якого створює slate.
Щойно в базі з'являється справжній admin, автором стає він: «Веб-борда» лишається лише за відсутності людей.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from application.ports.ids import IdGenerator
from application.ports.users import IdentityUnitOfWork
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User

# Не схожий на id людини в чаті (там число), тож із справжнім користувачем не зіткнеться.
BOARD_CHAT_USER_ID = ChatUserId("board")
BOARD_NAME = "Веб-борда"


@dataclass(frozen=True, kw_only=True)
class BoardAuthor:
    uow: Callable[[], IdentityUnitOfWork]
    ids: IdGenerator
    # `SLATE_BOOTSTRAP_USERS`: перша в списку людина — автор.
    bootstrap: Sequence[tuple[str, Role]] = ()

    async def resolve(self) -> User:
        async with self.uow() as tx:
            if self.bootstrap:
                first = await tx.users.find_by_chat_user_id(
                    ChatUserId(self.bootstrap[0][0])
                )
                if first is not None:
                    return first
            admin = await tx.users.first_admin(excluding=BOARD_CHAT_USER_ID)
            if admin is not None:
                return admin
            board = await tx.users.find_by_chat_user_id(BOARD_CHAT_USER_ID)
            if board is not None:
                return board
            created = User(
                id=UserId(self.ids.new()),
                chat_user_id=BOARD_CHAT_USER_ID,
                role=Role.ADMIN,
            )
            if await tx.users.add(created, name=BOARD_NAME):
                await tx.commit()
                return created
        # Паралельний виклик створив «Веб-борду» раніше.
        async with self.uow() as tx:
            board = await tx.users.find_by_chat_user_id(BOARD_CHAT_USER_ID)
        if board is None:
            raise RuntimeError("Не вдалося створити автора дій з борди")
        return board
