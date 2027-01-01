"""Дозаповнення жанрів творам, яким їх ще не записано."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.board.title import CARD_DETAILS_TTL
from application.ports.clock import Clock
from application.ports.job_queue import JsonValue
from application.ports.media import CardCatalog, CatalogUnavailable
from application.ports.works import WorksUnitOfWork

GENRES_JOB = "work_genres"
BATCH = 10  # творів за один запуск


@dataclass(frozen=True, kw_only=True)
class BackfillGenres:
    uow: Callable[[], WorksUnitOfWork]
    catalog: CardCatalog
    clock: Clock

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Питає каталог про твори без жанрів, по `BATCH` за запуск, і записує відповідь.

        Каталог не відповів про твір — не збій: адаптер уже записав причину в лог, а решту творів це не зупиняє.
        Твір пробують знову, коли каталог відповість, тож запуск без відповіді нічого не змінює.
        """
        now = self.clock.now()
        async with self.uow() as tx:
            works = await tx.works.without_genres(
                asked_before=now - CARD_DETAILS_TTL, limit=BATCH
            )
        for work in works:
            if work.tmdb_id is None:
                continue
            try:
                found = await self.catalog.card_details(work.tmdb_id, work.kind)
            except CatalogUnavailable:
                continue
            async with self.uow() as tx:
                if found is None:
                    await tx.works.mark_card_asked(work.id, now)
                else:
                    await tx.works.set_card_details(work.id, found, now)
                await tx.commit()
