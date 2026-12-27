"""Одна версія фільму чи сезону на телевізорі: стрім і скачане не лежать у Jellyfin разом.

Нова версія замінює стару лише тоді, коли вона вже на місці: скачування завершене й читається, стрім записаний.
Стара версія зникає, лише якщо нова містить усе, що в ній було (фільм; ті самі серії того самого сезону).
Файл, який зараз дивляться, чи Jellyfin, що не відповів, відкладають видалення: задача `one_version` повторюється.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import timedelta

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import DownloadsFolder, MediaServer, StrmLibrary
from application.ports.media import TitleMatch
from application.ports.remux import MediaFiles
from application.ports.torrents import Downloads
from application.ports.viewing import ViewingUnitOfWork

ONE_VERSION_JOB = "one_version"
STREAM_CLEANUP_JOB = "stream_cleanup"
RETRY_AFTER = timedelta(minutes=5)
MAX_STEPS = 288  # доба повторів, далі стара версія лишається людині


@dataclass(frozen=True, kw_only=True)
class OneVersion:
    viewing: Callable[[], ViewingUnitOfWork]
    downloads: Downloads
    media_server: MediaServer
    queue: JobQueue
    clock: Clock
    library: StrmLibrary | None  # None — теку `.strm` не задано
    files: MediaFiles | None  # None — теки скачувань нема
    folder: DownloadsFolder | None
    retry_after: timedelta = RETRY_AFTER

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Повтор відкладеної заміни: `h` — hash нової версії."""
        raise NotImplementedError

    async def after_download(self, info_hash: str) -> None:
        """Скачування завершене: стрім і старі скачування того самого твору, які воно покриває, прибираються."""
        raise NotImplementedError

    async def after_stream(self, info_hash: str) -> None:
        """Стрім записаний: скачані файли, які він покриває, прибираються."""
        raise NotImplementedError

    async def would_replace(
        self, match: TitleMatch | None, release_title: str
    ) -> list[str]:
        """Назви скачаних версій, які може видалити стрім цієї роздачі; порожньо — питати нічого."""
        raise NotImplementedError
