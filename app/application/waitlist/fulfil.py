"""Стрім чи скачування з повідомлення вдалося — тайтл більше не чекаємо."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from application.ports.job_queue import JsonValue
from application.ports.waitlist import WaitlistUnitOfWork
from application.waitlist.auto_done import AutoDone


@dataclass(frozen=True, kw_only=True)
class FulfilWait:
    uow: Callable[[], WaitlistUnitOfWork]
    done: AutoDone | None = None  # без нього автододавання не завершується

    async def __call__(self, payload: Mapping[str, JsonValue]) -> None:
        """Задачі з номера пошуку не мають `wait_id` і лист не чіпають; автоматичні запис не прибирають."""
        if "wait_id" not in payload:
            return
        auto = payload.get("auto")
        if isinstance(auto, dict):
            # Автододавання: запис лишається й шукає краще. Скачування закінчить `AutoDone.activate`.
            if auto.get("method") == "stream" and self.done is not None:
                await self.done.streamed(payload)
            return
        entry_id = UUID(hex=str(payload["wait_id"]))
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id, for_update=True)
            if entry is not None:
                # Значок «з листа» на стіні лишається, коли запису вже нема.
                await tx.waitlist.mark_added(entry)
                await tx.waitlist.remove(entry_id)
            await tx.commit()
