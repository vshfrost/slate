"""Одночасні виклики для тестів ядра: на anyio, бо asyncio у ядрі заборонено, а інфраструктури в core-тестах нема."""

from collections.abc import Awaitable
from typing import cast

from anyio import create_task_group


class TaskGroupConcurrently:
    async def settle[A, B](
        self, first: Awaitable[A], second: Awaitable[B]
    ) -> tuple[A | Exception, B | Exception]:
        results: list[object] = [None, None]

        async def run(place: int, call: Awaitable[object]) -> None:
            try:
                results[place] = await call
            except Exception as error:
                results[place] = error

        async with create_task_group() as group:
            group.start_soon(run, 0, first)
            group.start_soon(run, 1, second)
        return cast("tuple[A | Exception, B | Exception]", tuple(results))
