"""Порт сховища результатів пошуку: живуть 24 год, за ними працюють кнопки."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from application.ports.media import TitleMatch
from application.ports.unit_of_work import UnitOfWork
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.releases.file_facts import FileFacts, facts_from_json
from domain.series.episode_count import EpisodeCount
from domain.settings.values import DEFAULT_LANGUAGES, DEFAULT_MIN_QUALITY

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
    page_url: str = ""  # сторінка роздачі на трекері без ключів; порожньо — адреси нема
    doubt: bool = False  # не певно, що це той твір: показуємо назву роздачі
    langs: str = ""  # мови аудіодоріжок файлу через пробіл; порожньо — файл не читали
    on_disk: bool = True  # влізе на диск
    file: FileFacts | None = None  # дані файлу для журналу; None — файл не читали
    speed_mbps: float | None = (
        None  # виміряна чи оцінена швидкість, Мбіт/с; None — невідома
    )
    bitrate_mbps: float | None = None  # скільки потрібно для перегляду; None — невідомо
    unwanted: bool = (
        False  # після перевірки: мови зі списку нема, у видачі її не показуємо
    )
    unread: bool = False  # файл не вдалося прочитати
    retry_for: str = (
        ""  # мови (короткі коди через пробіл), для яких обрано другу спробу
    )
    retried: bool = False  # друга спроба зроблена
    language_state: str = (
        ""  # за файлом: confirmed, likely, unknown; порожньо — ще не перевірено
    )
    hidden: str = ""  # чому роздачі нема у видачі: no_language (мови зі списку нема), few_seeders (0–2 сідери)
    episodes: EpisodeCount | None = (
        None  # серії сезону за файлами роздачі; None — файли не читали
    )
    speed_source: str = ""  # звідки `speed_mbps`: measured, estimated (за сідерами); порожньо — невідома
    measured_at: str = ""  # коли виміряно (ISO 8601); порожньо — не виміряно
    long_check: str = (
        ""  # «Перевірити довше»: running, done, failed; порожньо — не просили
    )

    @classmethod
    def restore(cls, data: Mapping[str, Any]) -> SearchRow:
        """Рядок із запису `asdict(row)`: вкладені дані файлу знову стають класами."""
        file = data.get("file")
        episodes = data.get("episodes")
        fields = {
            **data,
            "file": None if file is None else facts_from_json(file),
            "episodes": None if episodes is None else EpisodeCount(**episodes),
        }
        return cls(**fields)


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
    match: TitleMatch | None = None  # твір TMDB, за яким шукали
    user_id: UserId | None = None  # хто шукав; None — записаний до появи авторів
    dropped: int = 0  # скільки роздач відсіяно як чужі
    title: str = ""  # назва твору з каталогу для заголовка; порожньо — каталог не знає
    year: int | None = None
    original: str = (
        ""  # мова, якою знято фільм (ISO 639-3); порожньо — невідома чи серіал
    )
    channel: Channel | None = None  # звідки шукали; None — невідомо (старі пошуки)
    pending: bool = False  # борда запустила пошук, воркер ще не шукав: рядків нема
    failure: str = ""  # чому пошук не вдався (і з борди, і з чату); порожньо — вдався
    languages: tuple[str, ...] = (
        DEFAULT_LANGUAGES  # мови зі списку на мить пошуку, у порядку груп
    )
    foreign: int = 0  # скільки роздач не перевіряли: у назві лише мови не зі списку
    below: int = 0  # скільки роздач відсіяно: нижчі за найнижчу якість чи екранки, яких не дозволено
    min_quality: str = DEFAULT_MIN_QUALITY  # найнижча якість на мить пошуку
    screeners: bool = False  # чи були дозволені екранки на мить пошуку
    space_left: int | None = (
        None  # скільки місця лишилося на мить надсилання; None — ще не рахували
    )
    space_counted: bool = (
        False  # `space_left` — справжній залишок, а не лише повний ліміт
    )
    shown: str = ""  # відбиток того, що зараз у повідомленні; збігся — правити не треба
    addressed: bool = False  # автору вже сказано, що пошук завершено: у результаті чи окремим повідомленням
    wait_id: UUID | None = (
        None  # пошук листа очікування: запис листа, для якого шукали; у чат не пишеться
    )
    reuse_key: str = (
        ""  # ключ, за яким той самий запит бере цей пошук; порожньо — не береться
    )
    finished_at: datetime | None = None  # коли перевірено все; None — пошук іде
    follows: UUID | None = (
        None  # пошук, який цей чекає: коли він завершиться, видача буде його копією
    )
    chosen: bool = False  # твір вибрала людина (`match`), а не вгадав пошук за текстом
    season: int | None = (
        None  # сезон вибраного серіалу; None — фільм чи пошук за текстом
    )


class SearchRepository(Protocol):
    async def save(self, record: SearchRecord) -> None:
        """Записує (повторно з тим самим id — замінює) й прибирає прострочені."""
        ...

    async def get(
        self, search_id: UUID, *, for_update: bool = False
    ) -> SearchRecord | None:
        """`for_update` — тримає запис заблокованим до кінця транзакції."""
        ...

    async def lock_reuse(self, reuse_key: str) -> None:
        """До кінця транзакції ніхто інший не бере й не займає цей ключ: два однакові запити не стають обидва першими."""
        ...

    async def reusable(self, reuse_key: str, *, exclude: UUID) -> list[SearchRecord]:
        """Пошуки з цим ключем, нові першими; `exclude` — сам запит, що шукає."""
        ...


class SearchUnitOfWork(UnitOfWork, Protocol):
    @property
    def searches(self) -> SearchRepository: ...
