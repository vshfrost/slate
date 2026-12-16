"""Окрема смуга воркера для довгих задач: одна на всі процеси."""

from sqlalchemy.ext.asyncio import AsyncEngine

from application.jobs.processor import JobProcessor


class ExclusiveLane:
    def __init__(self, engine: AsyncEngine, processor: JobProcessor) -> None:
        self._engine = engine
        self._processor = processor

    async def run_next(self) -> bool:
        return False
