"""Стрім чи скачування з повідомлення вдалося — тайтл більше не чекаємо."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from application.ports.job_queue import JsonValue
from application.ports.waitlist import WaitlistUnitOfWork


@dataclass(frozen=True, kw_only=True)
class FulfilWait:
    uow: Callable[[], WaitlistUnitOfWork]

    async def __call__(self, payload: Mapping[str, JsonValue]) -> None:
        """Задачі з номера пошуку не мають `wait_id` і лист не чіпають."""
        if "wait_id" not in payload:
            return
        async with self.uow() as tx:
            await tx.waitlist.remove(UUID(hex=str(payload["wait_id"])))
            await tx.commit()
