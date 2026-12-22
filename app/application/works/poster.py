"""Копія постера в slate: завантаження за задачею й віддача."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID

from application.ports.job_queue import JsonValue
from application.ports.posters import Posters
from application.ports.works import WorksUnitOfWork
from domain.works.match import small_poster_url

POSTER_JOB = "poster"


@dataclass(frozen=True, kw_only=True)
class FetchPoster:
    uow: Callable[[], WorksUnitOfWork]
    posters: Posters

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Зберігає повну й малу копії. Raises: PosterUnavailable — задачу повторять пізніше."""
        async with self.uow() as tx:
            work = await tx.works.get(UUID(str(payload["work_id"])))
        if work is None or work.has_poster or not work.poster_url:
            return  # твір злито з іншим чи копія вже є
        full = await self.posters.fetch(work.poster_url)
        small = await self.posters.fetch(small_poster_url(work.poster_url))
        async with self.uow() as tx:
            await tx.works.save_poster(work.id, full, small)
            await tx.commit()


@dataclass(frozen=True, kw_only=True)
class WorkPoster:
    uow: Callable[[], WorksUnitOfWork]

    async def execute(self, work_id: UUID, *, small: bool = False) -> bytes | None:
        """Копія постера; `None` — твору чи копії нема."""
        async with self.uow() as tx:
            return await tx.works.poster(work_id, small=small)
