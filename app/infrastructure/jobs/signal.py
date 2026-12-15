"""Будильник воркера на LISTEN/NOTIFY: окреме з'єднання слухає канал, поки воркер працює."""

from datetime import timedelta
from types import TracebackType
from typing import Any, Self

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from infrastructure.jobs.queue import CHANNEL


class PostgresJobSignal:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._conn: AsyncConnection | None = None

    async def __aenter__(self) -> Self:
        await self._listen()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self._close()

    async def wait(self, max_wait: timedelta) -> bool:
        """Сповіщення, що надійшли від `LISTEN`, не губляться, навіть якщо прийшли до виклику."""
        try:
            conn = await self._listen()
            raw = await conn.get_raw_connection()
            driver: Any = raw.driver_connection
            async for _ in driver.notifies(
                timeout=max_wait.total_seconds(), stop_after=1
            ):
                return True
        except BaseException:
            # З'єднання могло обірватися: наступний `wait` слухатиме заново, воркер тим часом звіряє чергу.
            await self._close()
            raise
        return False

    async def _listen(self) -> AsyncConnection:
        if self._conn is None:
            conn = await self._engine.connect()
            try:
                conn = await conn.execution_options(isolation_level="AUTOCOMMIT")
                await conn.execute(text(f"LISTEN {CHANNEL}"))
            except BaseException:
                await conn.close()
                raise
            self._conn = conn
        return self._conn

    async def _close(self) -> None:
        conn, self._conn = self._conn, None
        if conn is None:
            return
        try:
            await conn.execute(text("UNLISTEN *"))
        finally:
            await conn.close()
