"""Виконання задач воркером: захопити, виконати обробник, записати підсумок."""

from collections.abc import Awaitable, Callable, Mapping

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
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
        return False
