"""Порти контексту identity: сховище користувачів і unit of work, що його дає."""

from typing import Protocol

from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId
from domain.identity.user import ChatUserId, User


class UserRepository(Protocol):
    async def find_by_chat_user_id(self, chat_user_id: ChatUserId) -> User | None: ...

    async def chat_identity(self, user_id: UserId) -> tuple[ChatUserId, str] | None:
        """Id у чаті та імʼя людини; `None` — прив'язки нема."""
        ...

    async def first_admin(self, *, excluding: ChatUserId | None = None) -> User | None:
        """Admin, якого додали першим; `excluding` — id в чаті, який не рахується. `None` — admin-ів нема."""
        ...

    async def find_by_name(self, name: str) -> User | None:
        """Без урахування регістру; `None` — нема або таких кілька."""
        ...

    async def add(self, user: User, *, name: str = "") -> bool:
        """Користувач і його прив'язка до чату.

        `False` — цей id у чаті вже прив'язаний (паралельна реєстрація): не комітити.
        """
        ...

    async def set_name(self, user_id: UserId, name: str) -> None:
        """Імʼя з чату для історії переглянутого."""
        ...

    async def update(self, user: User) -> None: ...

    async def count(self) -> int: ...


class IdentityUnitOfWork(UnitOfWork, Protocol):
    @property
    def users(self) -> UserRepository: ...
