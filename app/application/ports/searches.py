"""Порт сховища результатів пошуку: живуть 24 год, за ними працюють кнопки."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

from application.ports.media import TitleMatch
from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId

SEARCH_TTL = timedelta(hours=24)


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchRow:
    """Рядок видачі: усе для видачі й запуску стріму чи скачування. `link` — без apikey, у чат не йде."""

    title: str
    link: str
    indexer: str
    size: int
    seeders: int
    res: str
    source: str
    hdr: str  # що покаже екран
    ua: bool
    advice: str
    info_hash: str = ""  # порожньо — ще невідомий
    owned: str = ""  # «✅ вже на стрімі» / «✅ скачано» / «✅ качається N%»
    check: str = ""  # короткий висновок перевірки файлу
    dv_note: str = ""  # профіль Dolby Vision у файлі інший, ніж у назві
    leechers: int = 0
    torrent_url: str = ""  # для оновлення серіалу; у чат не йде
    doubt: bool = False  # не певно, що це той твір: показуємо назву роздачі
    langs: str = ""  # мови аудіодоріжок файлу через пробіл; порожньо — файл не читали
    on_disk: bool = True  # влізе на диск


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchRecord:
    id: UUID
    query: str
    created_at: datetime
    message_id: str
    rows: tuple[SearchRow, ...]  # найкращі першими
    # Чи відома тривалість твору: без неї порада не скаже, чи роздача піде стрімом.
    rated: bool = False
    trailers: int = 0
    notes: tuple[str, ...] = ()
    page: int = 1  # відкрита сторінка: оновлення повідомлення її не перегортає
    match: TitleMatch | None = None  # твір TMDB, за яким шукали
    user_id: UserId | None = None  # хто шукав; None — записаний до появи авторів
    dropped: int = 0  # скільки роздач відсіяно як чужі
    title: str = ""  # назва твору з каталогу для заголовка; порожньо — каталог не знає
    year: int | None = None


class SearchRepository(Protocol):
    async def save(self, record: SearchRecord) -> None:
        """Записує (повторно з тим самим id — замінює) й прибирає прострочені."""
        ...

    async def get(
        self, search_id: UUID, *, for_update: bool = False
    ) -> SearchRecord | None:
        """`for_update` — тримає запис заблокованим до кінця транзакції."""
        ...


class SearchUnitOfWork(UnitOfWork, Protocol):
    @property
    def searches(self) -> SearchRepository: ...
