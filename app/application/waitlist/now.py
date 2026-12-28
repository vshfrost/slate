"""«Перевірити зараз»: перевірка запису листа не чекає розкладу."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.ports.waitlist import WaitlistUnitOfWork


@dataclass(frozen=True, kw_only=True)
class CheckWaitNow:
    uow: Callable[[], WaitlistUnitOfWork]
    queue: JobQueue
    clock: Clock

    async def execute(self, entry_id: UUID) -> None:
        """Ставить перевірку запису на зараз; `NotFound`, коли запису нема."""
        raise NotImplementedError
