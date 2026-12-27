"""Додавання належить твору: той самий твір — один запис, пізній id зливає записи."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from uuid import UUID

from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.works import WorksUnitOfWork
from application.works.poster import POSTER_JOB
from domain.works.match import same_work
from domain.works.work import Work, WorkFacts


@dataclass(frozen=True, kw_only=True)
class LinkWork:
    uow: Callable[[], WorksUnitOfWork]
    ids: IdGenerator
    queue: JobQueue

    async def execute(self, facts: WorkFacts) -> UUID:
        """Твір цього додавання: знайдений, доповнений або новий. Ставить задачу постера."""
        async with self.uow() as tx:
            work = await self.link(tx, facts)
            await tx.commit()
        await self.queue_poster(work)
        return work.id

    async def queue_poster(self, work: Work) -> None:
        """Ставить задачу копії постера, коли в твору є адреса й нема копії."""
        if work.poster_url and not work.has_poster:
            await self.queue.enqueue(POSTER_JOB, {"work_id": work.id.hex})

    async def link(self, tx: WorksUnitOfWork, facts: WorkFacts) -> Work:
        """Твір цього додавання в транзакції `tx`; задачу постера ставить `queue_poster` після коміту."""
        same = [w for w in await tx.works.of_kind(facts.kind) if same_work(w, facts)]
        keep = _pick(same, facts)
        if keep is None:
            created = Work(
                id=self.ids.new(),
                kind=facts.kind,
                title=facts.title,
                other_title=facts.other_title,
                year=facts.year,
                tmdb_id=facts.tmdb_id,
                imdb_id=facts.imdb_id,
                overview=facts.overview,
                poster_url=facts.poster_url,
            )
            await tx.works.add(created)
            return created
        # Твори без id, що збіглися за назвою, зливаються в один.
        for other in same:
            if other.id != keep.id and other.tmdb_id is None:
                await tx.works.merge(keep=keep.id, drop=other.id)
        filled = _filled(keep, facts)
        if filled != keep:
            await tx.works.update(filled)
        return filled


async def existing_work(tx: WorksUnitOfWork, facts: WorkFacts) -> Work | None:
    """Твір, до якого пішло б додавання з цими даними; `None` — для нього був би новий."""
    same = [w for w in await tx.works.of_kind(facts.kind) if same_work(w, facts)]
    return _pick(same, facts)


def _pick(same: list[Work], facts: WorkFacts) -> Work | None:
    """Твір, до якого йде додавання; `None` — нового. Кілька різних id без підстав вибрати — новий."""
    with_id = [w for w in same if w.tmdb_id is not None]
    if facts.tmdb_id is None and len({w.tmdb_id for w in with_id}) > 1:
        return None
    return next(iter(with_id), None) or next(iter(same), None)


def _filled(work: Work, facts: WorkFacts) -> Work:
    """Твір, доповнений тим, чого в ньому не було: пізній id, опис, постер, рік."""
    named = work.tmdb_id is None and facts.tmdb_id is not None
    return replace(
        work,
        title=facts.title if named else work.title,
        other_title=work.other_title or facts.other_title,
        year=work.year or facts.year,
        tmdb_id=work.tmdb_id or facts.tmdb_id,
        imdb_id=work.imdb_id or facts.imdb_id,
        overview=work.overview or facts.overview,
        poster_url=work.poster_url or facts.poster_url,
    )
