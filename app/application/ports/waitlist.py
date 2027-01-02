"""Порт листа очікування: тайтли, на які чекаємо кращу роздачу."""

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from application.ports.job_queue import JsonValue
from application.ports.searches import SearchRecord, SearchRow
from application.ports.unit_of_work import UnitOfWork
from domain.identity.ids import UserId
from domain.waitlist.conditions import DEFAULT_CONDITIONS, Conditions

# Записує в лист очікування, чому роздачу не додано: дані задачі, текст і чи роздача не читається.
WaitFailed = Callable[[Mapping[str, JsonValue], str, bool], Awaitable[None]]


@dataclass(frozen=True, slots=True, kw_only=True)
class Offer:
    """Роздачі з останнього повідомлення: за ними працюють його кнопки."""

    id: UUID
    rows: tuple[SearchRow, ...]  # у порядку кнопок
    kept: bool = (
        False  # людина відповіла «Ще чекаємо»: кнопки живуть, але тайтл знову чекаємо
    )
    # Повна видача перевірки, з якої взято роздачі; за нею борда показує картку знайденого. `None` — пропозиція старша.
    record: SearchRecord | None = None


AutoState = Literal["waiting", "adding", "better", "error"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Auto:
    """Автододавання запису: що додається чи додано й чому не вдалося; роздачі, яких автоматично більше не беруть."""

    state: AutoState  # `waiting` — нічого не додається, лише пам'ятаємо відмови
    method: Literal["stream", "download"] = "stream"
    quality: str = ""  # як на екрані: «4K HDR10»
    others: int = 0  # скільки ще підхожих варіантів було
    error: str = ""
    refused: tuple[str, ...] = ()  # лінки роздач, які не читаються
    # Hash версій, які замінює додавана роздача; порожньо — це перше додавання, а не заміна.
    replaces: tuple[str, ...] = ()
    # Скільки разів поспіль Jellyfin ще не бачив скачану заміну: за межею заміна скасовується.
    unseen: int = 0
    # Лінк кращої роздачі, якій бракувало місця і про яку вже сповістили; порожньо — браку місця не було.
    no_space: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class WaitEntry:
    id: UUID
    kind: Literal["movie", "tv"]
    tmdb_id: int
    ua: str  # назва з каталогу; порожньо — нема
    en: str
    year: int | None
    season: int | None  # лише серіал
    added_at: datetime
    # Ключ якості зі старих версій: один на весь тайтл, без мови (читається лише як нижня межа для мов без `qualities`).
    notified: tuple[int, ...] | None = None
    # Якість ▶️, про яку вже повідомляли, для кожної мови (короткий код → `Quality`).
    qualities: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    # Пошук, що зараз перевіряє тайтл (`SearchRecord.id`); `None` — перевірки нема.
    checking: UUID | None = None
    offer: Offer | None = None
    user_id: UserId | None = None  # хто додав; None — записаний до появи авторів
    poster: str | None = None  # https-адреса постера TMDB; None — нема
    # Умови очікування цього запису: їх записує `AddToWaitlist` із налаштувань на мить додавання.
    conditions: Conditions = DEFAULT_CONDITIONS
    # Лічильник правок умов і сезону: правка зі старою версією — конфлікт, чужі зміни не перезаписуються.
    version: int = 0
    # Коли остання перевірка завершилась (знайдено чи ні); `None` — ще не перевіряли.
    checked_at: datetime | None = None
    # Чому остання перевірка не вдалася (текст без адрес і ключів); порожньо — вдалася.
    check_error: str = ""
    # Автододавання; `None` — ще нічого не додавали.
    auto: Auto | None = None

    @property
    def stage(self) -> AutoState:
        """Де запис у листі: чекає, додається, шукає краще чи не вдалося додати."""
        return "waiting" if self.auto is None else self.auto.state

    @property
    def name(self) -> str:
        return self.ua or self.en

    @property
    def found(self) -> bool:
        """Знайшлося, і людина ще не вирішила: такий запис лежить на стіні, а не в розділі листа."""
        return self.offer is not None and not self.offer.kept


@dataclass(frozen=True, slots=True)
class CheckState:
    """Що видно людині про перевірки запису: чи йде, скільки роздач перевірено, коли остання й чому не вдалася."""

    checking: bool
    checked: int = 0
    total: int = 0
    at: datetime | None = None
    error: str = ""


class WaitlistRepository(Protocol):
    async def add(self, entry: WaitEntry) -> bool:
        """`False` — той самий тип, твір каталогу і сезон уже чекаємо."""
        ...

    async def get(
        self, entry_id: UUID, *, for_update: bool = False
    ) -> WaitEntry | None: ...

    async def all(self) -> list[WaitEntry]:
        """Найдавніші першими."""
        ...

    async def save(self, entry: WaitEntry) -> None:
        """Міняє `qualities`, `checking`, `offer`, `checked_at`, `check_error`, `auto`; прибраний запис не відновлює."""
        ...

    async def change(self, entry: WaitEntry) -> None:
        """Записує умови, сезон і версію запису, а при зміні сезону чи умов — і скинуті якості, перевірку, пропозицію й автододавання."""
        ...

    async def remove(self, entry_id: UUID) -> None: ...

    async def mark_added(self, entry: WaitEntry) -> None:
        """Твір записаного вже додано з листа: значок на стіні лишається, коли запис зникне."""
        ...


class WaitlistUnitOfWork(UnitOfWork, Protocol):
    @property
    def waitlist(self) -> WaitlistRepository: ...
