"""Виконання задач воркером: захопити, виконати обробник, записати підсумок."""

from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta

from application.ports.clock import Clock
from application.ports.job_queue import Job, JobAbandoned, JobQueue, JsonValue
from domain.jobs.ids import JobId
from domain.jobs.retry import RetryPolicy

# Скільки разів за тайм-аут покинутої задачі поновлюємо захоплення.
_BEATS = 3

type JobHandler = Callable[[Mapping[str, JsonValue]], Awaitable[None]]


class JobProcessor:
    def __init__(
        self,
        *,
        queue: JobQueue,
        handlers: Mapping[str, JobHandler],
        retry: RetryPolicy,
        clock: Clock,
        worker_id: str,
    ) -> None:
        self._queue = queue
        self._handlers = handlers
        self._retry = retry
        self._clock = clock
        self._worker_id = worker_id
        self._running: set[JobId] = set()

    async def run_next(self) -> bool:
        """Виконує одну готову задачу; `False` — готових задач нема."""
        job = await self.claim_next()
        if job is None:
            return False
        await self.execute(job)
        return True

    async def claim_next(self) -> Job | None:
        """Бере готову задачу, повернувши спершу покинуті; взяту треба віддати в `execute`."""
        await self._queue.release_abandoned(
            older_than=self._retry.abandoned_after,
            max_attempts=self._retry.max_attempts,
            keep=self._running,
        )
        job = await self._queue.claim(self._worker_id)
        if job is not None:
            self._running.add(job.id)
        return job

    async def execute(self, job: Job) -> None:
        """Обробник і підсумок взятої задачі."""
        try:
            await self._run(job)
        except Exception as error:
            abandoned = isinstance(error, JobAbandoned)
            delay = None if abandoned else self._retry.next_delay(job.attempts)
            retry_at = None if delay is None else self._clock.now() + delay
            await self._queue.fail(
                job.id,
                f"{type(error).__name__}: {error}",
                attempt=job.attempts,
                retry_at=retry_at,
            )
        else:
            await self._queue.complete(job.id, attempt=job.attempts)
        finally:
            self._running.discard(job.id)

    @property
    def beat_every(self) -> timedelta:
        """Як часто кликати `keep_alive`, щоб задачу не вважали покинутою."""
        return self._retry.abandoned_after / _BEATS

    async def keep_alive(self, job: Job) -> None:
        await self._queue.keep_alive(job.id, attempt=job.attempts)

    async def requeue(self, job: Job) -> None:
        """Перервану зупинкою задачу повертає в чергу."""
        await self._queue.requeue(job.id, attempt=job.attempts)

    async def _run(self, job: Job) -> None:
        handler = self._handlers.get(job.kind)
        if handler is None:
            raise LookupError(f"Нема обробника для задачі «{job.kind}»")
        await handler(job.payload)
