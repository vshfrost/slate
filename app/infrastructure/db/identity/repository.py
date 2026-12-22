"""Сховище користувачів на AsyncSession того ж unit of work."""

from uuid import UUID

from sqlalchemy import Select, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from domain.identity.ids import UserId
from domain.identity.role import Role
from domain.identity.user import ChatUserId, User
from infrastructure.db.identity.tables import TelegramUserRow, UserRow


class SqlAlchemyUserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_by_chat_user_id(self, chat_user_id: ChatUserId) -> User | None:
        query = _people().where(TelegramUserRow.chat_user_id == chat_user_id.value)
        row = (await self._session.execute(query)).first()
        return None if row is None else _user(*row)

    async def chat_identity(self, user_id: UserId) -> tuple[ChatUserId, str] | None:
        query = select(TelegramUserRow.chat_user_id, TelegramUserRow.name).where(
            TelegramUserRow.user_id == user_id.value
        )
        row = (await self._session.execute(query)).first()
        return None if row is None else (ChatUserId(row.chat_user_id), row.name)

    async def first_admin(self, *, excluding: ChatUserId | None = None) -> User | None:
        query = _people().where(UserRow.role == Role.ADMIN.value)
        if excluding is not None:
            query = query.where(TelegramUserRow.chat_user_id != excluding.value)
        row = (
            await self._session.execute(query.order_by(TelegramUserRow.seq).limit(1))
        ).first()
        return None if row is None else _user(*row)

    async def find_by_name(self, name: str) -> User | None:
        query = _people().where(func.lower(TelegramUserRow.name) == name.lower())
        found = (await self._session.execute(query.limit(2))).all()
        return _user(*found[0]) if len(found) == 1 else None

    async def add(self, user: User, *, name: str = "") -> bool:
        """`False` — цей id у чаті вже прив'язаний; тоді транзакцію не комітять."""
        self._session.add(UserRow(id=user.id.value, role=user.role.value))
        await self._session.flush()
        # Паралельна реєстрація тут чекає на чужий commit і тоді нічого не вставляє.
        added = await self._session.scalar(
            insert(TelegramUserRow)
            .values(
                chat_user_id=user.chat_user_id.value, user_id=user.id.value, name=name
            )
            .on_conflict_do_nothing(index_elements=[TelegramUserRow.chat_user_id])
            .returning(TelegramUserRow.user_id)
        )
        return added is not None

    async def update(self, user: User) -> None:
        await self._session.execute(
            update(UserRow)
            .where(UserRow.id == user.id.value)
            .values(role=user.role.value)
        )

    async def set_name(self, user_id: UserId, name: str) -> None:
        await self._session.execute(
            update(TelegramUserRow)
            .where(
                TelegramUserRow.user_id == user_id.value, TelegramUserRow.name != name
            )
            .values(name=name)
        )

    async def count(self) -> int:
        return (
            await self._session.scalar(select(func.count()).select_from(UserRow)) or 0
        )


def _people() -> Select[UUID, str, str]:
    return select(UserRow.id, TelegramUserRow.chat_user_id, UserRow.role).join(
        TelegramUserRow, TelegramUserRow.user_id == UserRow.id
    )


def _user(user_id: UUID, chat_user_id: str, role: str) -> User:
    return User(
        id=UserId(UUID(str(user_id))),
        chat_user_id=ChatUserId(chat_user_id),
        role=Role(role),
    )
