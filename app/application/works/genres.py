"""Дозаповнення жанрів творам, яким їх ще не записано."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.media import CardCatalog
from application.ports.works import WorksUnitOfWork

GENRES_JOB = "work_genres"
BATCH = 10  # творів за один запуск


@dataclass(frozen=True, kw_only=True)
class BackfillGenres:
    uow: Callable[[], WorksUnitOfWork]
    catalog: CardCatalog
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        raise NotImplementedError
