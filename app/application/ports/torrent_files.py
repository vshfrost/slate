"""Порт сховища файлів `.torrent`, які людина дала slate: живуть, поки ними користуються (до 15 хв без вибору)."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from application.ports.media import TitleMatch
from application.ports.unit_of_work import UnitOfWork
from application.ports.viewing import ViewingRepository
from application.ports.works import WorksRepository
from domain.identity.ids import UserId
from domain.releases.file_facts import FileFacts
from domain.releases.library import TorrentFile

TORRENT_FILE_TTL = timedelta(minutes=15)  # без вибору файл прибирається
KEEP_RECORD = timedelta(hours=24)  # стільки живе запис без вмісту
STORED_LINK = "slate-file:"  # лінк роздачі в рядку пошуку: вміст береться зі сховища
TRACKER = "файл .torrent"  # «трекер» запису журналу


class Stage(StrEnum):
    CONNECTING = "connecting"  # підключаємося до роздачі
    MEASURING = "measuring"  # міряємо швидкість
    READING = "reading"  # читаємо відео
    READY = "ready"  # порада є
    UNMEASURED = "unmeasured"  # виміряти не вдалось: поради нема
    FAILED = "failed"  # файл не прочитано; причина в `reason`
    CHOSEN = "chosen"  # вибір зроблено, додавання йде
    EXPIRED = "expired"  # 15 хв без вибору: вміст прибрано


class Choice(StrEnum):
    STREAM = "stream"
    DOWNLOAD = "download"


@dataclass(frozen=True, slots=True, kw_only=True)
class TorrentFileRecord:
    """Усе про файл. `content` — байти `.torrent` (з трекерами); `None` — вже прибрано."""

    id: UUID
    user_id: UserId
    created_at: datetime
    name: str
    info_hash: str
    files: tuple[TorrentFile, ...]
    size: int
    content: bytes | None
    stage: Stage = Stage.CONNECTING
    owned: str = ""  # «✅ вже на стрімі»; порожньо — ще не додано
    fits: bool = True  # влізе на диск
    match: TitleMatch | None = None  # твір, який пропонуємо
    doubt: bool = False  # не певні, що це він: у `options` кілька
    options: tuple[TitleMatch, ...] = ()  # твори з каталогу, з яких можна вибрати
    measured_mbps: float | None = None
    bitrate_mbps: float | None = None
    advice: str = ""  # порада; порожньо — нема
    limiter: str = ""  # що обмежує швидкість: «замір», «диск»
    check: str = ""  # короткий висновок перевірки файлу
    file: FileFacts | None = None
    reason: str = ""  # чому не прочитано
    auto: bool = False  # «Виріши за мене»
    choice: Choice | None = None
    note: str = ""  # що сталося з вибором («Виріши за мене» нічого не додав)


class TorrentFileRepository(Protocol):
    async def save(self, record: TorrentFileRecord) -> None:
        """Записує (повторно з тим самим id — замінює) й прибирає записи старші за добу."""
        ...

    async def get(
        self, record_id: UUID, *, for_update: bool = False
    ) -> TorrentFileRecord | None:
        """`for_update` — тримає запис заблокованим до кінця транзакції."""
        ...


class TorrentFileUnitOfWork(UnitOfWork, Protocol):
    @property
    def torrent_files(self) -> TorrentFileRepository: ...

    @property
    def viewing(self) -> ViewingRepository: ...

    @property
    def works(self) -> WorksRepository: ...
