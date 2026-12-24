"""«Перестати стежити» з картки борди: запис стеження зникає, торент і `.strm` лишаються."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.series import SeriesUnitOfWork
from domain.shared.errors import NotFound


@dataclass(frozen=True, kw_only=True)
class UnwatchRelease:
    uow: Callable[[], SeriesUnitOfWork]

    async def execute(self, info_hash: str) -> None:
        """`NotFound` — за цією роздачею не стежимо."""
        wanted = info_hash.lower()
        async with self.uow() as tx:
            found = [w for w in await tx.series.all() if w.info_hash.lower() == wanted]
            if not found:
                raise NotFound("Стеження нема")
            for watch in found:
                await tx.series.remove(watch.id)
            await tx.commit()
