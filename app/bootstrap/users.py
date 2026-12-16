"""Початкові користувачі в базі з SLATE_BOOTSTRAP_USERS. Запуск: `python -m bootstrap.users`
(контейнер робить це після міграцій, перед API). Повторний запуск безпечний; порожній список — нічого не робить.
"""

import asyncio
import logging

from application.identity.provision import ProvisionEntry, ProvisionUsers
from bootstrap.settings import Settings
from domain.identity.user import ChatUserId
from infrastructure.db.engine import create_engine
from infrastructure.db.unit_of_work import unit_of_work_factory
from infrastructure.ids import UuidGenerator

logger = logging.getLogger(__name__)


async def provision_users(settings: Settings) -> None:
    entries = [
        ProvisionEntry(ChatUserId(chat_user_id), role)
        for chat_user_id, role in settings.bootstrap_users
    ]
    if not entries:
        return
    engine = create_engine(settings.database_url.get_secret_value())
    try:
        use_case = ProvisionUsers(uow=unit_of_work_factory(engine), ids=UuidGenerator())
        await use_case.execute(entries)
    finally:
        await engine.dispose()
    logger.info("bootstrap: користувачів задано %d", len(entries))


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s"
    )
    asyncio.run(provision_users(Settings()))


if __name__ == "__main__":
    main()
