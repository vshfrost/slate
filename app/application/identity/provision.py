"""Початкові користувачі: bootstrap задає, хто з ким в який ролі. Повторний запуск безпечний."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace

from application.ports.ids import IdGenerator
from application.ports.users import IdentityUnitOfWork
from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User


@dataclass(frozen=True, slots=True)
class ProvisionEntry:
    chat_user_id: ChatUserId
    role: Role


class ProvisionUsers:
    """Створює користувача або міняє роль наявному; решту не чіпає."""

    def __init__(
        self, *, uow: Callable[[], IdentityUnitOfWork], ids: IdGenerator
    ) -> None:
        self._uow = uow
        self._ids = ids

    async def execute(self, entries: Sequence[ProvisionEntry]) -> None:
        async with self._uow() as tx:
            for entry in entries:
                existing = await tx.users.find_by_chat_user_id(entry.chat_user_id)
                if existing is None:
                    await tx.users.add(
                        User(
                            id=UserId(self._ids.new()),
                            chat_user_id=entry.chat_user_id,
                            role=entry.role,
                        )
                    )
                elif existing.role is not entry.role:
                    await tx.users.update(replace(existing, role=entry.role))
            await tx.commit()
