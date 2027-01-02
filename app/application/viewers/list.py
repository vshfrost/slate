"""Перелік акаунтів для розділу «Акаунти»."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.viewers import Viewer, ViewersUnitOfWork


@dataclass(frozen=True, kw_only=True)
class ListViewers:
    uow: Callable[[], ViewersUnitOfWork]

    async def execute(self) -> list[Viewer]:
        async with self.uow() as tx:
            return await tx.viewers.all()
