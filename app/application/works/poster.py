"""Копія постера в slate: завантаження за задачею й віддача."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from application.ports.job_queue import JsonValue
from application.ports.posters import Posters
from application.ports.works import WorksUnitOfWork

POSTER_JOB = "poster"


@dataclass(frozen=True, kw_only=True)
class FetchPoster:
    uow: Callable[[], WorksUnitOfWork]
    posters: Posters

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Зберігає повну й малу копії. Raises: PosterUnavailable — задачу повторять пізніше."""
        raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class WorkPoster:
    uow: Callable[[], WorksUnitOfWork]

    async def execute(self, work_id: UUID, *, small: bool = False) -> bytes | None:
        raise NotImplementedError
