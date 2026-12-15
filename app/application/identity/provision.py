"""Початкові користувачі: bootstrap задає, хто з ким в який ролі. Повторний запуск безпечний."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from application.ports.ids import IdGenerator
from application.ports.users import IdentityUnitOfWork
from domain.identity.role import Role
from domain.identity.user import ChatUserId


@dataclass(frozen=True, slots=True)
class ProvisionEntry:
    chat_user_id: ChatUserId
    role: Role


class ProvisionUsers:
    def __init__(
        self, *, uow: Callable[[], IdentityUnitOfWork], ids: IdGenerator
    ) -> None:
        self._uow = uow
        self._ids = ids

    async def execute(self, entries: Sequence[ProvisionEntry]) -> None:
        return None
