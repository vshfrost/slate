"""Окрема смуга воркера для довгих задач: задачу смуги виконує один процес за раз.

Замок — advisory lock Postgres на окремому з'єднанні: він зникає разом із процесом. Тому той,
хто його взяв, знає, що задачі смуги в стані `running` покинуті.
"""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.jobs.processor import JobProcessor

_KEY = 0x534C4154  # «SLAT»


class ExclusiveLane:
    def __init__(self, engine: AsyncEngine, processor: JobProcessor) -> None:
        self._engine = engine
        self._processor = processor

    async def run_next(self) -> bool:
        """`False` — задач нема чи смугу зайняв інший процес."""
        async with self._engine.connect() as conn:
            # Без транзакції: з'єднання годинами лише тримає замок.
            await conn.execution_options(isolation_level="AUTOCOMMIT")
            lock = {"key": _KEY}
            if not await conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), lock):
                return False
            try:
                return await self._processor.run_next()
            finally:
                await conn.execute(text("SELECT pg_advisory_unlock(:key)"), lock)
