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
        async with self.uow() as tx:
            version = await tx.viewing.version_of(info_hash)
            work = (
                None
                if version is None or version.work_id is None
                else await tx.works.get(version.work_id)
            )
            if work is None or work.tmdb_id is None:
                return False
            entries = await tx.waitlist.all()
        return any(
            entry.kind == work.kind
            and entry.tmdb_id == work.tmdb_id
            and entry.conditions.auto_add
            for entry in entries
        )
