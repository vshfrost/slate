"""Прибирання торентів замінених стрімів із TorrServer."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.library import LibraryUnavailable, StrmLibrary
from application.ports.torrents import TorrentStreamer, TorrentsUnavailable
from application.ports.viewing import ViewingUnitOfWork


@dataclass(frozen=True, kw_only=True)
class StreamCleanup:
    viewing: Callable[[], ViewingUnitOfWork]
    streamer: TorrentStreamer
    library: StrmLibrary | None  # None — теку `.strm` не задано

    async def __call__(self) -> bool:
        """Торенти замінених стрімів із TorrServer; `False` — комусь не вдалося, мітка лишилась."""
        async with self.viewing() as tx:
            pending = await tx.viewing.pending_cleanup()
        done = True
        for info_hash in pending:
            try:
                # `.strm`, що ще веде сюди (збірка кількох сезонів), тримає торент.
                if self.library is None or not await self.library.in_use(info_hash):
                    await self.streamer.remove(info_hash)
            except TorrentsUnavailable, LibraryUnavailable:
                done = False
                continue
            async with self.viewing() as tx:
                await tx.viewing.finish_cleanup(info_hash)
                await tx.commit()
        return done
