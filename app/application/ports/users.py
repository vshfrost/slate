"""Порти контексту identity: сховище користувачів і unit of work, що його дає."""

from typing import Protocol

from application.ports.unit_of_work import UnitOfWork
from domain.identity.user import ChatUserId, User


class UserRepository(Protocol):
    async def find_by_chat_user_id(self, chat_user_id: ChatUserId) -> User | None: ...

    async def add(self, user: User) -> None: ...

    async def update(self, user: User) -> None: ...

    async def count(self) -> int: ...


class IdentityUnitOfWork(UnitOfWork, Protocol):
    @property
    def users(self) -> UserRepository: ...
