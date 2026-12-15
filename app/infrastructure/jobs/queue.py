"""Черга задач у Postgres."""

from collections.abc import Mapping
from datetime import datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.clock import Clock
from application.ports.job_queue import Job, JsonValue
from domain.jobs.ids import JobId


class PostgresJobQueue:
    def __init__(self, engine: AsyncEngine, clock: Clock) -> None:
        self._engine = engine
        self._clock = clock

    async def enqueue(
        self,
        kind: str,
        payload: Mapping[str, JsonValue],
        *,
        unique_key: str | None = None,
        run_at: datetime | None = None,
    ) -> JobId | None:
        return None

    async def claim(self, worker: str) -> Job | None:
        return None

    async def complete(self, job_id: JobId) -> None:
        return None

    async def fail(
        self, job_id: JobId, error: str, *, retry_at: datetime | None
    ) -> None:
        return None

    async def release_abandoned(
        self, *, older_than: timedelta, max_attempts: int
    ) -> int:
        return 0
