"""Стрім чи скачування з повідомлення вдалося — тайтл більше не чекаємо."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.job_queue import JsonValue
from application.ports.waitlist import WaitlistUnitOfWork


@dataclass(frozen=True, kw_only=True)
class FulfilWait:
    uow: Callable[[], WaitlistUnitOfWork]

    async def __call__(self, payload: Mapping[str, JsonValue]) -> None:
        return None
