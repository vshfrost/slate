"""Файл `.torrent` від людини: що в ньому, твір із каталогу, вибір іншого твору й стан заміру."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.job_queue import JobQueue
from application.ports.media import TitleCatalog, TitleMatch
from application.ports.torrent_files import (
    Choice,
    Stage,
    TorrentFileRecord,
    TorrentFileUnitOfWork,
)
from application.ports.torrents import Downloads
from application.search.owned import OwnedLookup
from application.torrent_file.start import StartTorrentFile
from domain.identity.ids import UserId
from domain.releases.library import TorrentFile


@dataclass(frozen=True, slots=True, kw_only=True)
class TorrentFileView:
    """Те, що бачить людина й борда. Вмісту файлу й адрес трекерів тут нема."""

    id: UUID
    name: str
    size: int
    files: tuple[TorrentFile, ...]
    fits: bool  # влізе на диск
    owned: str  # «✅ вже на стрімі»; порожньо — ще не додано
    work: TitleMatch | None  # твір, який пропонуємо
    doubt: bool  # не певні: на вибір кілька творів
    options: tuple[TitleMatch, ...]
    stage: Stage
    measured_mbps: float | None
    bitrate_mbps: float | None
    advice: str
    limiter: str
    reason: str
    auto: bool
    choice: Choice | None
    note: str

    @property
    def why(self) -> str:
        return ""


def view_of(record: TorrentFileRecord) -> TorrentFileView:
    raise NotImplementedError


@dataclass(frozen=True, kw_only=True)
class TorrentFileDesk:
    uow: Callable[[], TorrentFileUnitOfWork]
    catalog: TitleCatalog
    owned: OwnedLookup
    downloads: Downloads
    queue: JobQueue
    clock: Clock
    ids: IdGenerator
    starter: StartTorrentFile
    limit_bytes: int  # скільки місця відведено скачуванням

    async def receive(self, content: bytes, user_id: UserId) -> TorrentFileView:
        raise NotImplementedError

    async def get(self, record_id: UUID) -> TorrentFileView:
        raise NotImplementedError

    async def works(self, record_id: UUID, query: str) -> tuple[TitleMatch, ...]:
        raise NotImplementedError

    async def pick(self, record_id: UUID, tmdb_id: int, kind: str) -> TorrentFileView:
        raise NotImplementedError

    async def choose(self, record_id: UUID, action: str) -> TorrentFileView:
        raise NotImplementedError
