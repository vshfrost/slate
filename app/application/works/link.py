"""Додавання належить твору: той самий твір — один запис, пізній id зливає записи."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.works import WorksUnitOfWork
from domain.works.work import WorkFacts


@dataclass(frozen=True, kw_only=True)
class LinkWork:
    uow: Callable[[], WorksUnitOfWork]
    ids: IdGenerator
    queue: JobQueue

    async def execute(self, facts: WorkFacts) -> UUID:
        """Твір цього додавання: знайдений, доповнений або новий. Ставить задачу постера."""
        raise NotImplementedError
