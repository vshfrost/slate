"""Чи серіал ще виходить: статус з TVmaze лягає на твір разом із перевіркою серіалів."""

from collections.abc import Callable

from application.ports.media import CatalogUnavailable, TitleCatalog
from application.ports.series import SeriesUnitOfWork


async def refresh_running(
    uow: Callable[[], SeriesUnitOfWork], catalog: TitleCatalog, tmdb_id: int | None
) -> None:
    """TVmaze мовчить чи серіалу не знає — лишається попередній статус."""
    if tmdb_id is None:
        return
    try:
        running = await catalog.show_running(tmdb_id)
    except CatalogUnavailable:
        return
    if running is None:
        return
    async with uow() as tx:
        await tx.works.set_running(tmdb_id, running)
        await tx.commit()
