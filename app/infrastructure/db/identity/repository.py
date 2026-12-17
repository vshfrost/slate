"""Сховище користувачів на AsyncSession того ж unit of work."""

from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from infrastructure.db.identity.tables import UserRow


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_by_chat_user_id(self, chat_user_id: ChatUserId) -> User | None:
        row = await self._session.scalar(
            select(UserRow).where(UserRow.chat_user_id == chat_user_id.value)
        )
        return None if row is None else _user(row)

    async def find_by_name(self, name: str) -> User | None:
        rows = await self._session.scalars(
            select(UserRow).where(func.lower(UserRow.name) == name.lower()).limit(2)
        )
        found = rows.all()
        return _user(found[0]) if len(found) == 1 else None

    async def add(self, user: User) -> None:
        self._session.add(
            UserRow(
                id=user.id.value,
                chat_user_id=user.chat_user_id.value,
                role=user.role.value,
            )
        )
        await self._session.flush()

    async def update(self, user: User) -> None:
        await self._session.execute(
            update(UserRow)
            .where(UserRow.id == user.id.value)
            .values(role=user.role.value)
        )

    async def set_name(self, user_id: UserId, name: str) -> None:
        await self._session.execute(
            update(UserRow)
            .where(UserRow.id == user_id.value, UserRow.name != name)
            .values(name=name)
        )

    async def count(self) -> int:
        return (
            await self._session.scalar(select(func.count()).select_from(UserRow)) or 0
        )


def _user(row: UserRow) -> User:
    return User(
        id=UserId(UUID(str(row.id))),
        chat_user_id=ChatUserId(row.chat_user_id),
        role=Role(row.role),
    )
