"""Порт історії переглянутого й журналу замірів швидкості."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from application.ports.unit_of_work import UnitOfWork
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.file_facts import FileFacts
from domain.viewing.authorship import Addition
from domain.viewing.download_result import DownloadResult
from domain.viewing.speed_calibration import SpeedSample


@dataclass(frozen=True, slots=True, kw_only=True)
class View:
    """Хто, що, в якій якості, з якого трекера й коли поставив на стрім чи скачування."""

    id: UUID
    user_id: UserId
    title: str
    quality: str
    tracker: str
    info_hash: str
    watched_at: datetime
    downloaded: bool = False  # позначка «скачано»
    size: int = 0  # байт; лише для скачування
    note: str = ""
    series: bool = False  # роздача серіалу, а не фільму
    # Усе, що slate знав про роздачу в мить додавання. `None` — невідомо (старі записи,
    # файл не перевірявся); лінк трекера з ключем сюди не потрапляє.
    original_title: str | None = None  # назва роздачі на трекері
    release_size: int | None = None  # байт
    seeders: int | None = None
    leechers: int | None = None
    advice: str | None = None
    check_verdict: str | None = None  # короткий висновок перевірки файлу
    file: FileFacts | None = None
    work_id: UUID | None = None  # твір, до якого належить додавання
    channel: Channel | None = None  # звідки додали; None — невідомо (старі записи)


@dataclass(frozen=True, slots=True)
class JournalEntry:
    """Рядок списку журналу додавань."""

    id: UUID
    title: str
    quality: str
    downloaded: bool  # скачування; інакше стрім
    watched_at: datetime
    who: str  # імʼя з чату; порожньо — людина ще не писала
    role: str


@dataclass(frozen=True, slots=True, kw_only=True)
class JournalCard:
    """Усе, що журнал зберіг про запис; `None` — невідомо. Лінка з ключем трекера тут нема."""

    title: str
    quality: str
    downloaded: bool
    series: bool
    watched_at: datetime
    who: str  # імʼя з чату; порожньо — людина ще не писала
    role: str
    tracker: str
    info_hash: str
    size: int  # байт скачаного; 0 — невідомо
    note: str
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
    channel: Channel | None = None  # звідки додали; None — невідомо


@dataclass(frozen=True, slots=True)
class UnlinkedView:
    """Додавання без твору."""

    id: UUID
    title: str
    series: bool


@dataclass(frozen=True, slots=True)
class UnfinishedDownload:
    """Скачування в журналі, чий кінець ще не записано."""

    view_id: UUID
    started_at: datetime
    size: int  # байт, як знали при додаванні; 0 — невідомо


class ViewingRepository(Protocol):
    async def add_view(self, view: View) -> bool:
        """Повторний запис з тим самим id нічого не додає й повертає `False`."""
        ...

    async def journal(self, *, limit: int, offset: int) -> list[JournalEntry]:
        """Усі додавання, найновіші першими."""
        ...

    async def journal_card(self, view_id: UUID) -> JournalCard | None:
        """`None` — запису нема."""
        ...

    async def additions(self, *, until: datetime) -> list[Addition]:
        """Усе, що додали не пізніше за `until`."""
        ...

    async def await_note(
        self, user_id: UserId, view_id: UUID, asked_at: datetime
    ) -> None:
        """Чекає нотатку від людини; попереднє очікування замінюється."""
        ...

    async def take_awaited_note(self, user_id: UserId) -> tuple[UUID, datetime] | None:
        """Знімає очікування й віддає `(запис, коли спитали)`."""
        ...

    async def downloaded_sizes(self, info_hashes: Collection[str]) -> dict[str, int]:
        """hash → розмір скачування з історії: поки qBittorrent його не знає."""
        ...

    async def add_sample(
        self, sample_id: UUID, sample: SpeedSample, measured_at: datetime
    ) -> bool:
        """Повторний запис з тим самим id нічого не додає."""
        ...

    async def set_peak_speed(self, view_id: UUID, peak_mbps: float | None) -> None:
        """Пікова швидкість заміру стріму в записі журналу; `None` — не виміряно."""
        ...

    async def unfinished_downloads(self, info_hash: str) -> list[UnfinishedDownload]:
        """Скачування цього торента, чий кінець ще не записано."""
        ...

    async def finish_download(self, view_id: UUID, result: DownloadResult) -> None: ...

    async def hashes_of_work(self, *, kind: str, tmdb_id: int) -> set[str]:
        """hash усіх додавань твору (стрім і скачування): чи він ще на телевізорі, каже TorrServer і qBittorrent."""
        ...

    async def without_work(self) -> list[UnlinkedView]:
        """Додавання, що ще не належать твору."""
        ...

    async def set_work(self, view_id: UUID, work_id: UUID) -> None: ...

    async def set_files_kept(self, info_hash: str, kept: bool) -> None:
        """Усі записи цієї роздачі (hash без урахування регістру): файли лишились чи прибрані."""
        ...

    async def set_remux_result(self, info_hash: str, result: str) -> None:
        """Результат авторемуксу в усіх записах скачування цього торента."""
        ...


class ViewingUnitOfWork(UnitOfWork, Protocol):
    @property
    def viewing(self) -> ViewingRepository: ...
