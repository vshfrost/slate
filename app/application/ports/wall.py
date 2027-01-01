"""Порт читання стіни борди: твори, додавання й перегляди одним зрізом."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.viewing import SeasonProgress
from application.ports.waitlist import WaitlistUnitOfWork
from domain.releases.file_facts import FileFacts


@dataclass(frozen=True, slots=True)
class WallWork:
    id: UUID
    title: str
    other_title: str
    year: int | None
    has_poster: bool
    running: bool | None  # серіал ще виходить; `None` — невідомо
    kind: str = ""  # movie чи tv
    tmdb_id: int | None = None  # невідомий — каталог мовчав при додаванні
    genres: tuple[str, ...] = ()  # точні жанри з довідника


@dataclass(frozen=True, slots=True)
class WallAddition:
    """Додавання (стрім чи скачування); `work_id` `None` — твору нема, лише назва роздачі.

    `info_hash` порожній — перенесене зі старого агента: hash невідомий.
    """

    view_id: UUID
    work_id: UUID | None
    title: str
    info_hash: str
    added_at: datetime
    replaced: bool = False  # стрім замінено новішою роздачею
    channel: str | None = None  # звідки додали: board, telegram; `None` — невідомо
    opened: bool = True  # картку тайтла після цього додавання відкривали


@dataclass(frozen=True, slots=True)
class WallPlayed:
    """Запис «переглянуто» з Jellyfin; `work_id` `None` — твір невідомий."""

    id: UUID
    work_id: UUID | None
    title: str
    year: int | None
    played_at: datetime
    season: int | None = None  # серіал: сезон запису
    last_episode: int | None = None  # серіал: остання додивлена серія сезону


@dataclass(frozen=True, slots=True)
class WallPlayVersion:
    """Роздача, яку дивилися, як її бачили в мить перегляду; `replaced` — тепер її на телевізорі нема."""

    info_hash: str  # нижній регістр
    name: str
    quality: str
    downloaded: bool
    replaced: bool


@dataclass(frozen=True, slots=True)
class WallPlay:
    """Один перегляд (фільм чи серія); `version` `None` — версія невідома."""

    season: int | None
    episode: int | None
    at: datetime
    version: WallPlayVersion | None


@dataclass(frozen=True, slots=True)
class WallSeries:
    """Сезон, за яким slate стежить: яка роздача, скільки серій, нових і чи роздача жива."""

    info_hash: str  # нижній регістр
    season: int
    have: int
    total: int
    new: int
    stale: bool  # роздача не оновлюється (мертва)
    enabled: bool = (
        True  # стеження ввімкнене; вимкнене лишає запис, щоб увімкнути знову
    )
    off_reason: str = ""  # чому вимкнено без людини: `replaced`
    tracker: str = ""  # трекер роздачі; порожньо — записано до появи поля
    downloaded: bool = False  # скачаний сезон (qBittorrent), а не стрім
    updatable: bool = True  # посилання на оновлення збережено


@dataclass(frozen=True, slots=True, kw_only=True)
class WallRelease:
    """Одне додавання з усім, що журнал зберіг для картки; `None` — невідомо."""

    title: str
    quality: str
    tracker: str
    info_hash: str
    added_at: datetime
    downloaded: bool
    who: str  # імʼя з чату; порожньо — невідомо
    channel: str | None
    original_title: str | None
    release_size: int | None
    seeders: int | None
    leechers: int | None
    advice: str | None
    check_verdict: str | None
    file: FileFacts | None
    peak_mbps: float | None
    average_mbps: float | None
    download_seconds: float | None
    download_complete: bool | None
    remux_result: str | None
    audio_languages: tuple[str, ...] | None = None  # коли даних файлу нема
    replaced: bool = False  # стрім замінено новішою роздачею
    progress: SeasonProgress | None = (
        None  # серії сезону; `None` — невідомо чи не серіал
    )


class WallRepository(Protocol):
    async def works(self) -> list[WallWork]: ...

    async def additions(self) -> list[WallAddition]: ...

    async def from_waitlist(self) -> set[tuple[str, int]]:
        """(тип, id TMDB) творів, які додано з листа очікування."""
        ...

    async def played(self) -> list[WallPlayed]: ...

    async def plays(self, played_ids: Collection[UUID]) -> list[WallPlay]:
        """Перегляди цих записів «переглянуто», найновіші першими."""
        ...

    async def series(self, info_hashes: Collection[str]) -> list[WallSeries]:
        """Стеження за цими роздачами (hash у нижньому регістрі)."""
        ...

    async def with_new_episodes(self) -> set[str]:
        """Hash (нижній регістр) роздач, за якими стежимо й чиї нові серії ще не переглянуто."""
        ...

    async def open(self, info_hashes: Collection[str]) -> None:
        """Картку тайтла з цими роздачами (hash у нижньому регістрі) відкрито: «ще не відкрито» знято."""
        ...

    async def kept(self) -> set[str]:
        """Hash (нижній регістр) роздач, чий торент прибрано, а файли лишились у Jellyfin."""
        ...

    async def releases(
        self, info_hashes: Collection[str], view_ids: Collection[UUID] = ()
    ) -> list[WallRelease]:
        """Усі додавання цих роздач (hash у нижньому регістрі) й записи без hash за id, найновіші першими."""
        ...


class WallUnitOfWork(WaitlistUnitOfWork, Protocol):
    """Стіна читає й лист очікування: знайдене лежить на ній."""

    @property
    def wall(self) -> WallRepository: ...
