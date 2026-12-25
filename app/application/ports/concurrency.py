"""Порт одночасних викликів: застосунок не імпортує asyncio, тож паралельність дає адаптер."""

from collections.abc import Awaitable
from typing import Protocol


class Concurrently(Protocol):
    async def settle[A, B](
        self, first: Awaitable[A], second: Awaitable[B]
    ) -> tuple[A | Exception, B | Exception]:
        """Обидва виклики йдуть разом; кожен дає результат або свою помилку, один не чекає другого.

        Скасування й інші `BaseException` не повертаються, а летять далі.
        """
        ...
