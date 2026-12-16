"""Після «▶️ Стрім» серіалу: чи стежити за роздачею."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import time
from uuid import UUID

from application.ports.clock import Clock
from application.ports.media import TitleCatalog
from application.ports.searches import SearchRecord, SearchRow
from application.ports.series import SeriesUnitOfWork
from domain.releases.library import TorrentFile


@dataclass(frozen=True, slots=True, kw_only=True)
class StreamedSeries:
    """Щойно доданий на стрім серіал: торент, його файли й тека `.strm`."""

    watch_id: UUID
    info_hash: str
    files: Sequence[TorrentFile]
    name: str
    year: int | None


@dataclass(frozen=True, kw_only=True)
class RegisterSeries:
    uow: Callable[[], SeriesUnitOfWork]
    catalog: TitleCatalog
    clock: Clock
    times: tuple[time, ...]

    async def execute(
        self, streamed: StreamedSeries, record: SearchRecord, row: SearchRow
    ) -> str:
        """Рядок для відповіді людині."""
        return ""
