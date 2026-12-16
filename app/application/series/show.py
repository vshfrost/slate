"""`/series` і «перестати стежити»."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from application.ports.messenger import Messenger
from application.ports.series import SeriesUnitOfWork


@dataclass(frozen=True, kw_only=True)
class SeriesList:
    uow: Callable[[], SeriesUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self, *, admin: bool) -> None:
        return None

    async def unwatch(self, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні."""
        return True
