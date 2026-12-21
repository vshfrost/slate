"""Оновлення бібліотек, яке не вдалося одразу, повторює черга задач."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta

from application.ports.clock import Clock
from application.ports.job_queue import JobQueue, JsonValue
from application.ports.library import MediaServer, MediaServerUnavailable

LIBRARY_REFRESH_JOB = "library_refresh"
RETRY_AFTER = timedelta(seconds=30)  # далі паузи зростають за правилами черги


async def refresh_or_later(
    media_server: MediaServer, queue: JobQueue, clock: Clock
) -> bool:
    """`False` — Jellyfin не відповів, і оновлення поставлено в чергу."""
    try:
        await media_server.refresh()
    except MediaServerUnavailable:
        await queue.enqueue(LIBRARY_REFRESH_JOB, {}, run_at=clock.now() + RETRY_AFTER)
        return False
    return True


@dataclass(frozen=True, kw_only=True)
class RefreshLibraries:
    media_server: MediaServer

    async def execute(self, payload: Mapping[str, JsonValue]) -> None:
        """Збій летить далі: чергу повторить задачу."""
        await self.media_server.refresh()
