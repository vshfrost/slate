"""Чи може файл цього скачування бути замінений кращою версією з листа очікування."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from application.ports.viewing import ViewingUnitOfWork
from application.ports.waitlist import WaitlistUnitOfWork
from application.ports.works import WorksUnitOfWork


class ReplaceableUnitOfWork(
    ViewingUnitOfWork, WorksUnitOfWork, WaitlistUnitOfWork, Protocol
):
    """Журнал, твори й лист в одній транзакції."""


@dataclass(frozen=True, kw_only=True)
class Replaceable:
    uow: Callable[[], ReplaceableUnitOfWork]

    async def __call__(self, info_hash: str) -> bool:
        """`True` — твір роздачі чекає в листі з автододаванням: краща версія замінить цей файл сама."""
        raise NotImplementedError
