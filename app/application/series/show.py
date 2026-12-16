"""`/series` і «перестати стежити»."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from uuid import UUID
from zoneinfo import ZoneInfo

from application.ports.messenger import Messenger, OutgoingMessage
from application.ports.series import SeriesUnitOfWork
from application.series import replies


@dataclass(frozen=True, kw_only=True)
class SeriesList:
    uow: Callable[[], SeriesUnitOfWork]
    messenger: Messenger
    zone: ZoneInfo

    async def show(self, *, admin: bool) -> None:
        async with self.uow() as tx:
            watches = await tx.series.all()
        await self.messenger.send(replies.listing(watches, self.zone, admin=admin))

    async def unwatch(self, data: Mapping[str, object]) -> bool:
        """`False` — дані кнопки хибні. Торент і `.strm` лишаються."""
        raw = data.get("w")
        if not isinstance(raw, str):
            return False
        try:
            watch_id = UUID(hex=raw)
        except ValueError:
            return False
        async with self.uow() as tx:
            watch = await tx.series.get(watch_id)
            await tx.series.remove(watch_id)
            await tx.commit()
        await self.messenger.send(
            OutgoingMessage(title=replies.TITLE, text=replies.GONE)
            if watch is None
            else replies.unwatched(watch)
        )
        return True
