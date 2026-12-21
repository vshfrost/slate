"""Черга задач у Postgres: `FOR UPDATE SKIP LOCKED` для захоплення, NOTIFY для пробудження воркерів.

Кожна операція — окрема коротка транзакція. Задача лишається в таблиці після виконання,
тому ключ унікальності зайнятий назавжди (розклад спирається на це).
"""

import logging
from collections.abc import Collection, Mapping
from datetime import datetime, timedelta

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from application.ports.clock import Clock
from application.ports.job_queue import Job, JobState, JsonValue
from domain.jobs.ids import JobId
from infrastructure.db.jobs.tables import JobRow

logger = logging.getLogger(__name__)

CHANNEL = "slate_jobs"
ABANDONED_REASON = "воркер перестав відповідати"

# Порожній `only` — усі види.
_CLAIM = text(
    """
    UPDATE jobs
    SET state = 'running', attempts = attempts + 1, locked_by = :worker, locked_at = :now
    WHERE id = (
        SELECT id FROM jobs
        WHERE state = 'queued' AND run_at <= :now
            AND (cardinality(CAST(:only AS text[])) = 0 OR kind = ANY(CAST(:only AS text[])))
            AND NOT kind = ANY(CAST(:skip AS text[]))
        ORDER BY run_at, created_at, id
        LIMIT 1
        FOR UPDATE SKIP LOCKED
    )
    RETURNING id, kind, payload, attempts
    """
)


class PostgresJobQueue:
    def __init__(
        self,
        engine: AsyncEngine,
        clock: Clock,
        *,
        only: Collection[str] = (),
        skip: Collection[str] = (),
    ) -> None:
        """`only` — брати й повертати лише ці види задач, `skip` — крім цих."""
        self._only = only
        self._skip = skip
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
        now = self._clock.now()
        statement = (
            insert(JobRow)
            .values(
                kind=kind,
                payload=payload,
                unique_key=unique_key,
                run_at=run_at or now,
                created_at=now,
            )
            .on_conflict_do_nothing(index_elements=[JobRow.unique_key])
            .returning(JobRow.id)
        )
        async with self._engine.begin() as conn:
            job_id = (await conn.execute(statement)).scalar()
            if job_id is None:
                return None
            # NOTIFY доставляється після commit цієї транзакції.
            await conn.execute(
                text("SELECT pg_notify(:channel, :kind)"),
                {"channel": CHANNEL, "kind": kind},
            )
        return JobId(job_id)

    async def newest(self, kind: str) -> Mapping[str, JsonValue] | None:
        statement = (
            select(JobRow.payload)
            .where(JobRow.kind == kind)
            .order_by(JobRow.created_at.desc(), JobRow.id.desc())
            .limit(1)
        )
        async with self._engine.connect() as conn:
            payload: Mapping[str, JsonValue] | None = await conn.scalar(statement)
        return payload

    async def claim(self, worker: str) -> Job | None:
        async with self._engine.begin() as conn:
            row = (
                await conn.execute(
                    _CLAIM,
                    {
                        "worker": worker,
                        "now": self._clock.now(),
                        "only": list(self._only),
                        "skip": list(self._skip),
                    },
                )
            ).first()
        if row is None:
            return None
        return Job(
            id=JobId(row.id), kind=row.kind, payload=row.payload, attempts=row.attempts
        )

    async def complete(self, job_id: JobId, *, attempt: int) -> None:
        await self._finish(
            job_id,
            attempt,
            state=JobState.SUCCEEDED,
            finished_at=self._clock.now(),
        )

    async def fail(
        self, job_id: JobId, error: str, *, attempt: int, retry_at: datetime | None
    ) -> None:
        if retry_at is None:
            await self._finish(
                job_id,
                attempt,
                state=JobState.FAILED,
                finished_at=self._clock.now(),
                last_error=error,
            )
        else:
            await self._finish(
                job_id,
                attempt,
                state=JobState.QUEUED,
                run_at=retry_at,
                last_error=error,
            )

    async def keep_alive(self, job_id: JobId, *, attempt: int) -> None:
        try:
            await self._update_claimed(job_id, attempt, locked_at=self._clock.now())
        except SQLAlchemyError, OSError:
            logger.warning("Не вдалося поновити захоплення задачі", exc_info=True)

    async def requeue(self, job_id: JobId, *, attempt: int) -> None:
        await self._finish(
            job_id,
            attempt,
            state=JobState.QUEUED,
            run_at=self._clock.now(),
            attempts=attempt - 1,
        )

    async def release_abandoned(
        self,
        *,
        older_than: timedelta,
        max_attempts: int,
        keep: Collection[JobId] = (),
    ) -> int:
        now = self._clock.now()
        abandoned = (
            JobRow.state == JobState.RUNNING,
            JobRow.locked_at <= now - older_than,
            JobRow.kind.not_in(self._skip),
            JobRow.id.not_in([job_id.value for job_id in keep]),
            *((JobRow.kind.in_(self._only),) if self._only else ()),
        )
        exhausted = update(JobRow).where(*abandoned, JobRow.attempts >= max_attempts)
        retried = update(JobRow).where(*abandoned, JobRow.attempts < max_attempts)
        release = {"locked_by": None, "locked_at": None, "last_error": ABANDONED_REASON}
        async with self._engine.begin() as conn:
            failed = await conn.execute(
                exhausted.values(state=JobState.FAILED, finished_at=now, **release)
            )
            requeued = await conn.execute(
                retried.values(state=JobState.QUEUED, run_at=now, **release)
            )
        return failed.rowcount + requeued.rowcount

    async def _finish(self, job_id: JobId, attempt: int, **values: object) -> None:
        await self._update_claimed(
            job_id, attempt, **{"locked_by": None, "locked_at": None, **values}
        )

    async def _update_claimed(
        self, job_id: JobId, attempt: int, **values: object
    ) -> None:
        # Номер спроби — «токен» захоплення: після тайм-ауту задачу могла взяти інша спроба,
        # і підсумок запізнілого воркера не має її перезаписати.
        statement = (
            update(JobRow)
            .where(
                JobRow.id == job_id.value,
                JobRow.state == JobState.RUNNING,
                JobRow.attempts == attempt,
            )
            .values(**values)
        )
        async with self._engine.begin() as conn:
            await conn.execute(statement)
