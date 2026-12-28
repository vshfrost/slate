"""«Перевірити зараз»: перевірка запису листа не чекає розкладу."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue
from application.ports.waitlist import WaitlistUnitOfWork
from application.waitlist.check_job import WAIT_CHECK_JOB, check_payload
from domain.shared.errors import NotFound

NO_ENTRY = "Запису вже нема в листі"


@dataclass(frozen=True, kw_only=True)
class CheckWaitNow:
    uow: Callable[[], WaitlistUnitOfWork]
    queue: JobQueue
    clock: Clock

    async def execute(self, entry_id: UUID) -> None:
        """Ставить перевірку запису на зараз; `NotFound`, коли запису нема.

        Планові задачі стоять у черзі зі своїми ключами й часом: вони лишаються як були. Перевірка, що вже йде,
        вдруге не стартує (`WaitSearch`): ручна лише приєднується до неї.
        """
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        if entry is None:
            raise NotFound(NO_ENTRY)
        now = self.clock.now()
        await self.queue.enqueue(
            WAIT_CHECK_JOB,
            check_payload(entry),
            unique_key=f"{WAIT_CHECK_JOB}:{entry.id.hex}:now:{now.isoformat()}",
            run_at=now,
        )
