"""Тимчасові торенти TorrServer: перевірка файлу й звірка назв перед скачуванням.

Один hash можуть читати кілька задач одразу: прибирає його остання, і лише поки він досі тимчасовий.
"""

from collections import Counter
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, nullcontext, suppress

from application.ports.torrents import (
    TorrentFile,
    TorrentSource,
    TorrentStreamer,
    TorrentsUnavailable,
)
from domain.releases.ownership import CHECK_TITLE


class TemporaryTorrents:
    """Один на застосунок: лічильник тих, хто зараз тримає торент."""

    def __init__(self, lock: AbstractAsyncContextManager[object] | None = None) -> None:
        # Замок на додавання й прибирання; самі читання йдуть одночасно.
        self._lock = lock or nullcontext()
        self._holders: Counter[str] = Counter()

    async def take(
        self,
        streamer: TorrentStreamer,
        source: TorrentSource,
        within: Callable[[], float],
    ) -> bool:
        """`True` — торент тимчасовий, і після читання треба викликати `release`."""
        ours = ""
        try:
            async with self._lock:
                # Свіжий список: поки читали .torrent, інша задача могла додати чи прибрати.
                title = (await streamer.listed()).get(source.info_hash)
                if title is None or title == CHECK_TITLE:
                    # CHECK_TITLE — торент іншої перевірки чи лишок перерваної.
                    ours = source.info_hash  # ще до add: збій теж прибираємо
                    self._holders[ours] += 1
                if title is None:
                    await streamer.add(source, CHECK_TITLE, within())
        except BaseException:
            if ours:
                with suppress(TorrentsUnavailable):
                    await self.release(streamer, ours)
            raise
        return bool(ours)

    def holding(self, info_hash: str) -> bool:
        """Чи читає торент хтось у цьому застосунку просто зараз."""
        return self._holders[info_hash] > 0

    async def release(self, streamer: TorrentStreamer, info_hash: str) -> None:
        async with self._lock:
            self._holders[info_hash] -= 1
            if self._holders[info_hash] > 0:
                return
            del self._holders[info_hash]
            # Стрім чи серіал могли тим часом узяти його під своєю назвою.
            if (await streamer.listed()).get(info_hash) == CHECK_TITLE:
                await streamer.remove(info_hash)

    async def files(
        self, streamer: TorrentStreamer, source: TorrentSource, within: float
    ) -> list[TorrentFile]:
        """Список файлів роздачі; порожній — не дочекалися."""
        ours = await self.take(streamer, source, lambda: within)
        try:
            return await streamer.files(source.info_hash, within)
        finally:
            if ours:
                await self.release(streamer, source.info_hash)
