"""Початкові користувачі в базі. Запуск: `python -m bootstrap.users` (контейнер робить це перед API)."""

import asyncio
import logging

from bootstrap.settings import Settings


async def provision_users(settings: Settings) -> None:
    return None


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s"
    )
    asyncio.run(provision_users(Settings()))


if __name__ == "__main__":
    main()
