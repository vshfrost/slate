"""Порт історії переглянутого й журналу замірів швидкості."""

from collections.abc import Collection, Sequence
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


@dataclass(frozen=True, slots=True)
class SeasonProgress:
    """Скільки серій сезону є в роздачі й чи її можна оновлювати за посиланням трекера."""

    season: int
    have: int
    total: int | None  # `None` — скільки всього, невідомо
    update_url: str = ""  # без apikey; порожньо — оновити не можна
    block: str = ""  # чому не можна: `magnet` чи `own_torrent`


@dataclass(frozen=True, slots=True, kw_only=True)
class ActiveRelease:
    """Активне додавання роздачі (не замінене й не прибране): з нього вмикається стеження."""

    view_id: UUID
    title: str
    release_title: str  # назва роздачі на трекері
    tracker: str
    downloaded: bool
    work_id: UUID | None
    progress: SeasonProgress | None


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
    # Коди мов аудіо, коли самих даних файлу нема (перенесені зі старого агента записи).
    audio_languages: tuple[str, ...] | None = None
    channel: Channel | None = None  # звідки додали; None — невідомо (старі записи)
    season: int | None = None  # сезон стріму серіалу; None — фільм чи кілька сезонів
    progress: SeasonProgress | None = None  # серії сезону; None — не серіал чи невідомо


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
    replaced: bool = False  # стрім замінено новішою роздачею
    cleanup_pending: bool = False  # торент замінено, але з TorrServer ще не прибрано


@dataclass(frozen=True, slots=True)
class UnlinkedView:
    """Додавання без твору."""

    id: UUID
    title: str
    series: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class UnhashedView:
    """Перенесений зі старого агента запис стріму: hash роздачі невідомий."""

    id: UUID
    title: str
    original_title: str | None
    release_size: int | None
    series: bool
    work_id: UUID | None


@dataclass(frozen=True, slots=True)
class UnfinishedDownload:
    """Скачування в журналі, чий кінець ще не записано."""

    view_id: UUID
    started_at: datetime
    size: int  # байт, як знали при додаванні; 0 — невідомо


@dataclass(frozen=True, slots=True)
class Version:
    """Версія твору на телевізорі: активний стрім чи скачування (торент чи збережений без нього файл)."""

    info_hash: str  # нижній регістр
    title: str
    downloaded: bool
    series: bool
    work_id: UUID | None
    files_kept: bool = False  # торент прибрано, файли лишились
    kept_path: str = ""  # де лишились (очима qBittorrent); порожньо — невідомо
    release_title: str = ""  # назва роздачі на трекері; порожньо — невідомо
    file: FileFacts | None = None  # дані файлу; `None` — файл не читали
    episodes: int | None = None  # серій сезону в версії; `None` — фільм чи невідомо


@dataclass(frozen=True, slots=True, kw_only=True)
class PlayedVersion:
    """Роздача, яку дивилися: знімок на мить перегляду, тож заміна його не міняє."""

    info_hash: str  # нижній регістр
    title: str  # назва роздачі в журналі
    quality: str
    downloaded: bool  # скачування; інакше стрім


class ViewingRepository(Protocol):
    async def add_view(self, view: View) -> bool:
        """Повторний запис з тим самим id нічого не додає й повертає `False`."""
        ...

    async def complete_view(self, view: View) -> None:
        """Дописує запису з тим самим id назву на трекері, розмір, сіди й мови, яких він ще не знає."""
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

    async def unhashed_streams(self) -> list[UnhashedView]:
        """Записи стрімів без hash, найновіші першими."""
        ...

    async def bind_stream(
        self, view_id: UUID, info_hash: str, *, series: bool, season: int | None
    ) -> None:
        """Запис без hash стає записом цієї роздачі."""
        ...

    async def set_files_kept(self, info_hash: str, kept: bool, path: str = "") -> None:
        """Усі записи цієї роздачі (hash без урахування регістру): файли лишились чи прибрані.

        `path` — де лишились (шлях торента очима qBittorrent); без нього збережений файл не замінюється.
        """
        ...

    async def version_of(self, info_hash: str) -> Version | None:
        """Остання версія цієї роздачі; `None` — у журналі її нема."""
        ...

    async def versions_of_work(self, work_id: UUID) -> list[Version]:
        """Активні стріми й скачування твору, по одній версії на роздачу."""
        ...

    async def lock_scope(self, keys: Sequence[str]) -> None:
        """До кінця транзакції ніхто інший не замінює стрім з цими ключами (тека `.strm` фільму чи сезону)."""
        ...

    async def active_stream_hashes(
        self, *, work_id: UUID, season: int | None
    ) -> set[str]:
        """hash активних стрімів цього твору й сезону (нижній регістр)."""
        ...

    async def replace_streams(
        self, info_hashes: Collection[str], *, at: datetime, hold: bool = False
    ) -> None:
        """Стріми цих роздач заміненні; їхні торенти ще треба прибрати з TorrServer.

        `hold` — торенти прибирати ще рано (заміну не перевірено): мітку ставить `mark_cleanup`.
        """
        ...

    async def mark_cleanup(self, info_hashes: Collection[str]) -> None:
        """Замінені стріми цих роздач віддано на прибирання торентів із TorrServer."""
        ...

    async def switch_release(
        self,
        old_hash: str,
        new_hash: str,
        *,
        file: FileFacts | None,
        check_verdict: str | None,
        downloaded: bool = False,
    ) -> None:
        """Роздачу оновив трекер: активний стрім із hash `old_hash` стає цією роздачею.

        Хто, коли, звідки й якість лишаються; дані файлу — нові, `None` — невідомо. Повтор нічого не міняє.
        `downloaded` — те саме для скачаного сезону: файли ті самі, тож їхні дані лишаються.
        """
        ...

    async def retire_download(self, info_hash: str, *, at: datetime) -> None:
        """Скачану роздачу замінено чи прибрано з телевізора в мить `at`; стрімів це не стосується."""
        ...

    async def version_at(
        self, *, work_id: UUID, season: int | None, at: datetime
    ) -> PlayedVersion | None:
        """Роздача твору (для серіалу — сезону), активна в мить `at`.

        `None` — невідомо: активної нема чи їх кілька з однаковим початком. Стрім активний від додавання до
        заміни, скачування — від кінця скачування до заміни.
        """
        ...

    async def restore_streams(self, info_hashes: Collection[str]) -> None:
        """Замінені стріми знову активні (заміну скасовано): торент у TorrServer прибирати не треба."""
        ...

    async def pending_cleanup(self) -> list[str]:
        """hash роздач, чиї стріми всі замінені, а торент ще в TorrServer."""
        ...

    async def finish_cleanup(self, info_hash: str) -> None:
        """Торент прибрано (чи знову потрібен): прибирати нічого."""
        ...

    async def set_remux_result(self, info_hash: str, result: str) -> None:
        """Результат авторемуксу в усіх записах скачування цього торента."""
        ...

    async def set_progress(self, info_hash: str, progress: SeasonProgress) -> None:
        """Серії сезону в активних записах цього hash (не замінених і не прибраних)."""
        ...

    async def active_release(self, info_hash: str) -> ActiveRelease | None:
        """Найновіше активне додавання цього hash; `None` — нема, замінене чи прибране."""
        ...


class ViewingUnitOfWork(UnitOfWork, Protocol):
    @property
    def viewing(self) -> ViewingRepository: ...
