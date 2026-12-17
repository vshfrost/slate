"""Що лежить у `telegram_users` — для кроків BDD, що дивляться в саму базу."""

from anyio.from_thread import BlockingPortal
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

Person = tuple[str, str, str, str]  # id у чаті, id користувача, імʼя, роль


def telegram_people(portal: BlockingPortal, engine: AsyncEngine) -> list[Person]:
    async def fetch() -> list[Person]:
        async with engine.connect() as conn:
            assert await conn.scalar(text("SELECT to_regclass('telegram_users')")), (
                "таблиці telegram_users нема"
            )
            rows = await conn.execute(
                text(
                    "SELECT t.chat_user_id, t.user_id, t.name, u.role "
                    "FROM telegram_users t JOIN users u ON u.id = t.user_id "
                    "ORDER BY t.chat_user_id"
                )
            )
            return [(r.chat_user_id, str(r.user_id), r.name, r.role) for r in rows]

    return portal.call(fetch)


def register_person(
    portal: BlockingPortal,
    engine: AsyncEngine,
    chat_user_id: str,
    user_id: str,
    name: str,
) -> None:
    """Людина, що вже є в базі з роллю user — записана напряму, без коду застосунку."""

    async def insert() -> None:
        async with engine.begin() as conn:
            assert await conn.scalar(text("SELECT to_regclass('telegram_users')")), (
                "таблиці telegram_users нема"
            )
            await conn.execute(
                text("INSERT INTO users (id, role) VALUES (:id, 'user')"),
                {"id": user_id},
            )
            await conn.execute(
                text(
                    "INSERT INTO telegram_users (chat_user_id, user_id, name) "
                    "VALUES (:chat, :id, :name)"
                ),
                {"chat": chat_user_id, "id": user_id, "name": name},
            )

    portal.call(insert)
