"""Одночасні виклики на event loop."""

import asyncio
from collections.abc import Awaitable
from typing import cast


class AsyncioConcurrently:
    async def settle[A, B](
        self, first: Awaitable[A], second: Awaitable[B]
    ) -> tuple[A | Exception, B | Exception]:
        results = await asyncio.gather(first, second, return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException) and not isinstance(result, Exception):
                raise result
        return cast("tuple[A | Exception, B | Exception]", tuple(results))
