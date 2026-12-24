"""Черга задач і ліміт скачувань для `/metrics`: лише читання з бази."""

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.metrics import DatabaseReading, SourceUnavailable
from application.settings.profile import CurrentProfile

_OPEN = text(
    "SELECT state, count(*) FROM jobs WHERE state IN ('queued', 'running') GROUP BY state"
)
_FINISHED = text(
    "SELECT kind, state, count(*) FROM jobs WHERE state IN ('succeeded', 'failed') GROUP BY kind, state"
)
_OLDEST_DUE = text(
    "SELECT min(run_at) FROM jobs WHERE state = 'queued' AND run_at <= :now"
)


class PostgresMetricsDatabase:
    def __init__(self, engine: AsyncEngine, profile: CurrentProfile) -> None:
        self._engine = engine
        self._profile = profile

    async def read(self, now: datetime) -> DatabaseReading:
        try:
            async with self._engine.connect() as conn:
                open_jobs = {row[0]: row[1] for row in await conn.execute(_OPEN)}
                finished = {
                    (row[0], row[1]): row[2] for row in await conn.execute(_FINISHED)
                }
                oldest = (await conn.execute(_OLDEST_DUE, {"now": now})).scalar_one()
            limit = (await self._profile.current()).limit_bytes
        except (SQLAlchemyError, OSError) as error:
            raise SourceUnavailable(type(error).__name__) from None
        return DatabaseReading(
            queued=open_jobs.get("queued", 0),
            running=open_jobs.get("running", 0),
            finished=finished,
            oldest_due_seconds=0.0
            if oldest is None
            else (now - oldest).total_seconds(),
            download_limit_bytes=limit,
        )
