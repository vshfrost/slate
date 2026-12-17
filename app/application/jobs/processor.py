"""Виконання задач воркером: захопити, виконати обробник, записати підсумок."""

from collections.abc import Awaitable, Callable, Mapping

from application.ports.clock import Clock
from application.ports.job_queue import Job, JobAbandoned, JobQueue, JsonValue
from domain.jobs.retry import RetryPolicy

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

    async def run_next(self) -> bool:
        """Виконує одну готову задачу; `False` — готових задач нема."""
        await self._queue.release_abandoned(
            older_than=self._retry.abandoned_after,
            max_attempts=self._retry.max_attempts,
        )
        job = await self._queue.claim(self._worker_id)
        if job is None:
            return False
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
        return True

    async def _run(self, job: Job) -> None:
        handler = self._handlers.get(job.kind)
        if handler is None:
            raise LookupError(f"Нема обробника для задачі «{job.kind}»")
        await handler(job.payload)
