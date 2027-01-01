"""Стіна борди: усе, що є в slate, один тайтл — одна картка; спершу доступні, у кожній частині новіші вище.

Джерела: додавання й перегляди з бази, торенти TorrServer і qBittorrent. Додане поза slate (торент без
запису в журналі) теж на стіні, без дати, тож стоїть у кінці своєї частини. Тимчасовий торент перевірки й чужа категорія
qBittorrent не показуються. Недоступне джерело не ламає стіну: збій називається у відповіді.
"""

import hashlib
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final, Literal
from uuid import UUID

from application.ports.torrents import (
    Downloads,
    DownloadTorrent,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.waitlist import WaitEntry
from application.ports.wall import WallAddition, WallUnitOfWork, WallWork
from domain.identity.channel import Channel
from domain.releases.download_problem import Problem
from domain.releases.ownership import CHECK_TITLE, DOWNLOAD_CATEGORY
from domain.viewing.authorship import plain_name
from domain.works.genres import main_genres
from domain.works.release_head import release_head

TORRSERVER: Final = "torrserver"
QBITTORRENT: Final = "qbittorrent"

# Фільтри стіни: tv — «На телевізорі», all — «Усе додане» (вся стіна), series — «Серіали»,
# watched — «Переглянуте», downloading — «Скачуються».
WallFilter = Literal["tv", "all", "series", "watched", "downloading"]

# Нові фільтри колекції (SL-232): тип, період виходу, доступність, швидкий фільтр і порядок.
WallKind = Literal["movie", "tv"]
WallPeriod = Literal["from2020", "2010s", "2000s", "before2000"]
WallAvailability = Literal["ready", "downloading", "problem", "unavailable"]
WallQuick = Literal["unwatched", "new_episodes"]
WallSort = Literal["relevance", "added", "title", "year", "last_played"]

# Українська абетка власним ключем сортування: локаль сервера порядку не визначає.
_ALPHABET: Final = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_APOSTROPHES: Final = "'’ʼ`"
_FROM_2020: Final = 2020
_FROM_2010: Final = 2010
_FROM_2000: Final = 2000


@dataclass(frozen=True, slots=True)
class WallItem:
    id: str
    title: str
    year: int | None
    poster: str | None
    available: bool
    downloading: int | None  # відсоток 0..99 найповільнішої роздачі, що качається
    watched: bool
    found: bool  # знайшлося з листа очікування, чекає рішення людини
    wishlist: bool  # додано з листа очікування
    unopened: bool = (
        False  # додано з Telegram чи листа очікування, картку ще не відкривали
    )
    new_episodes: bool = False  # у серіалі є нові непереглянуті серії
    problem: Problem | None = (
        None  # скачування зупинилось: помилка, зниклі файли чи зависання
    )
    kind: WallKind | None = None  # тип твору; `None` — тайтл без твору


@dataclass(frozen=True, slots=True)
class WallPage:
    items: list[WallItem]
    total: int
    unavailable: list[str]  # TORRSERVER, QBITTORRENT


@dataclass(slots=True)
class Entry:
    key: str
    title: str
    year: int | None = None
    work: WallWork | None = None
    added_at: datetime | None = None
    played_at: datetime | None = None
    played_season: int | None = None  # сезон і серія найновішого перегляду серіалу
    played_episode: int | None = None
    played_ids: list[UUID] = field(default_factory=list)  # записи «переглянуто» тайтла
    hashes: set[str] = field(default_factory=set)
    unhashed: list[UUID] = field(default_factory=list)  # додавання без hash роздачі
    # Роздачі, чиї додавання всі замінені новішими: на телевізорі їх нема, хоч торент ще може бути.
    replaced: set[str] = field(default_factory=set)
    watched: bool = False
    found: WaitEntry | None = None  # запис листа з роздачами, що чекає рішення
    wishlist: bool = False
    # Додавання, після яких картку ще не відкривали: з Telegram і будь-яке.
    unopened_telegram: bool = False
    unopened_any: bool = False
    unopened_since: datetime | None = None  # коли додано найновіше з них

    def take(self, addition: WallAddition) -> None:
        """Додавання тайтла: роздача, дата останнього додавання й чи відкривали картку після нього."""
        self.added_at = max(self.added_at or addition.added_at, addition.added_at)
        if not addition.info_hash:
            # Перенесене зі старого агента: торента нема, тож нічого відтворити й нема нового.
            self.unhashed.append(addition.view_id)
            return
        self.hashes.add(addition.info_hash.lower())
        if not addition.opened:
            self.unopened_any = True
            self.unopened_since = max(
                self.unopened_since or addition.added_at, addition.added_at
            )
            self.unopened_telegram |= addition.channel == Channel.TELEGRAM.value

    @property
    def unopened(self) -> bool:
        """Додано з Telegram чи листа очікування, картку ще не відкривали; лише для тайтла з роздачею."""
        return self.unopened_telegram or (self.wishlist and self.unopened_any)

    @property
    def moment(self) -> datetime | None:
        found_at = None if self.found is None else self.found.added_at
        return self.added_at or self.played_at or found_at


@dataclass(frozen=True, slots=True)
class Gathered:
    """Усе, з чого складається стіна: записи (новіші першими) і стан джерел."""

    entries: list[Entry]
    streams: dict[str, str]  # hash (нижній регістр) → назва в TorrServer
    progress: dict[str, float]  # hash → частка скачаного в категорії slate
    torrents: dict[str, DownloadTorrent]  # hash → торент категорії slate
    kept: set[str]  # hash: торент прибрано, файли лишились у Jellyfin
    outside: dict[str, str]  # hash → назва торента, якого нема в журналі
    fresh: set[str]  # hash: за роздачею стежимо, є нові непереглянуті серії
    unavailable: list[str]


@dataclass(frozen=True, kw_only=True)
class BuildWall:
    uow: Callable[[], WallUnitOfWork]
    streamer: TorrentStreamer
    downloads: Downloads

    async def execute(  # noqa: PLR0913 — запит, фільтр і шість нових параметрів контракту окремо
        self,
        *,
        offset: int,
        limit: int,
        query: str = "",
        view: WallFilter = "all",
        kind: WallKind | None = None,
        period: WallPeriod | None = None,
        availability: WallAvailability | None = None,
        quick: WallQuick | None = None,
        sort: WallSort | None = None,
        genre: str | None = None,
    ) -> WallPage:
        """Стіна частиною: зібрати → відфільтрувати → відсортувати → порахувати `total` → вирізати порцію.

        `query` — слова в назвах і році, `view` і нові фільтри діють разом («і»); `sort` не задано — чинний порядок.
        """
        gathered = await self.gather()
        words = query.casefold().split()
        shown = [
            (entry, item)
            for entry in gathered.entries
            if matches(entry, words)
            for item in [wall_item(entry, gathered)]
            if passes(view, entry, item)
            and (kind is None or item.kind == kind)
            and (period is None or period_of(item.year) == period)
            and (availability is None or availability_of(item) == availability)
            and (quick is None or passes_quick(quick, item))
            and (genre is None or genre in work_main_genres(entry.work))
        ]
        if sort is not None:
            shown.sort(key=lambda pair: sort_key(sort, *pair))
        return WallPage(
            items=[item for _, item in shown[offset : offset + limit]],
            total=len(shown),
            unavailable=gathered.unavailable,
        )

    async def genres(self) -> list[str]:
        """Основні жанри колекції за абеткою: лише ті, що є хоч у одного твору на стіні."""
        gathered = await self.gather()
        return sorted(
            set().union(*(work_main_genres(entry.work) for entry in gathered.entries))
        )

    async def gather(self) -> Gathered:
        async with self.uow() as tx:
            works = await tx.wall.works()
            additions = await tx.wall.additions()
            played = await tx.wall.played()
            kept = await tx.wall.kept()
            fresh = await tx.wall.with_new_episodes()
            from_waitlist = await tx.wall.from_waitlist()
            waiting = [e for e in await tx.waitlist.all() if e.found]
        unavailable: list[str] = []
        try:
            streaming = await self.streamer.listed()
        except TorrentsUnavailable:
            streaming = {}
            unavailable.append(TORRSERVER)
        progress: dict[str, float] = {}
        owned: dict[str, DownloadTorrent] = {}
        names: dict[str, str] = {}
        try:
            for torrent in await self.downloads.torrents():
                if torrent.category == DOWNLOAD_CATEGORY:
                    progress[torrent.info_hash.lower()] = torrent.progress
                    owned[torrent.info_hash.lower()] = torrent
                    names[torrent.info_hash.lower()] = torrent.name
        except TorrentsUnavailable:
            unavailable.append(QBITTORRENT)

        entries = Entries(works)
        # hash, у якого є незамінене додавання
        live = {a.info_hash.lower() for a in additions if not a.replaced}
        for addition in additions:
            entry = entries.of(addition.work_id, addition.title, None, release=True)
            entry.take(addition)
        for record in played:
            entry = entries.of(record.work_id, record.title, record.year, release=False)
            entry.watched = True
            entry.played_ids.append(record.id)
            if entry.played_at is None or record.played_at >= entry.played_at:
                entry.played_at = record.played_at
                entry.played_season = record.season
                entry.played_episode = record.last_episode
        for wait in waiting:
            entries.of_wait(wait).found = wait
        for entry in entries.all():
            work = entry.work
            if work is not None and (work.kind, work.tmdb_id) in from_waitlist:
                entry.wishlist = True
        for entry in entries.all():
            entry.replaced = entry.hashes - live
        known = {h for entry in entries.all() for h in entry.hashes}
        streams = {h.lower(): title for h, title in streaming.items()}
        outside = {
            info_hash: title
            for info_hash, title in {**names, **streams}.items()
            if info_hash not in known and title != CHECK_TITLE
        }
        for info_hash, title in outside.items():
            entries.of(None, title or info_hash, None, release=True).hashes.add(
                info_hash
            )

        # Спершу доступні, у кожній частині новіші за останнім додаванням; без дати — в кінці своєї частини.
        # Назва й ключ розв'язують рівну дату, тож порядок однозначний і порції не дублюються.
        ordered = sorted(
            entries.all(),
            key=lambda e: (
                not is_available(e, streams, progress, kept),
                e.moment is None,
                -(e.moment.timestamp() if e.moment else 0),
                e.title,
                e.key,
            ),
        )
        return Gathered(
            entries=ordered,
            streams=streams,
            progress=progress,
            torrents=owned,
            kept=kept,
            outside=outside,
            fresh=fresh,
            unavailable=unavailable,
        )


class Entries:
    """Записи стіни: твір — за id, без твору — за назвою (збігається з назвою твору — до нього)."""

    def __init__(self, works: list[WallWork]) -> None:
        self._by_key: dict[str, Entry] = {}
        self._works = {work.id: work for work in works}
        self._by_name: dict[str, WallWork] = {}
        self._by_tmdb = {
            (work.kind, work.tmdb_id): work for work in works if work.tmdb_id
        }
        for work in works:
            for name in (work.title, work.other_title):
                if plain := plain_name(name):
                    self._by_name.setdefault(plain, work)

    def all(self) -> list[Entry]:
        return list(self._by_key.values())

    def of_wait(self, wait: WaitEntry) -> Entry:
        """Знайдене з листа: до твору з тим самим id TMDB чи назвою, інакше — окремий тайтл."""
        work = self._by_tmdb.get((wait.kind, wait.tmdb_id))
        for name in (wait.ua, wait.en):
            if work is None and (plain := plain_name(name)):
                work = self._by_name.get(plain)
        if work is not None:
            return self._entry(f"work:{work.id}", work.title, work.year, work)
        return self._entry(f"name:{plain_name(wait.name)}", wait.name, wait.year, None)

    def of(
        self, work_id: UUID | None, title: str, year: int | None, *, release: bool
    ) -> Entry:
        """`release` — назва роздачі з позначками якості й сезону; інакше це вже назва тайтла."""
        work = self._works.get(work_id) if work_id is not None else None
        head, head_year = release_head(title) if release else (title, None)
        if work is None:
            work = self._by_name.get(plain_name(head))
        if work is not None:
            return self._entry(f"work:{work.id}", work.title, work.year, work)
        return self._entry(f"name:{plain_name(head)}", head, year or head_year, None)

    def _entry(
        self, key: str, title: str, year: int | None, work: WallWork | None
    ) -> Entry:
        if key not in self._by_key:
            self._by_key[key] = Entry(key=key, title=title, year=year, work=work)
        return self._by_key[key]


WAIT_PREFIX = (
    "w-"  # адреса картки знайденого за записом листа: `/title/w-<id>`; веде сповіщення
)


def title_id(entry: Entry) -> str:
    """Id тайтла на стіні й у адресі картки: id твору, без твору — хеш ключа."""
    if entry.work:
        return str(entry.work.id)
    return "t-" + hashlib.sha256(entry.key.encode()).hexdigest()[:16]


def is_available(
    entry: Entry,
    streams: Collection[str],
    progress: dict[str, float],
    kept: Collection[str],
) -> bool:
    """Є що відтворити: торент у TorrServer, докачаний у qBittorrent чи прибраний із файлами в Jellyfin."""
    owned = entry.hashes - entry.replaced
    return (
        any(h in streams for h in owned)
        or any(progress.get(h, 0) >= 1 for h in owned)
        or any(h in kept for h in owned)
    )


def wall_item(entry: Entry, gathered: Gathered) -> WallItem:
    owned = entry.hashes - entry.replaced
    problems = {
        h: problem
        for h in sorted(owned)
        if (torrent := gathered.torrents.get(h)) is not None
        and (problem := torrent.problem) is not None
    }
    # Роздача з помилкою не качається: її відсоток активним не показуємо.
    loading = [
        gathered.progress[h]
        for h in owned
        if h in gathered.progress and gathered.progress[h] < 1 and h not in problems
    ]
    return WallItem(
        id=title_id(entry),
        title=entry.title,
        year=entry.year,
        poster=poster_of(entry, ""),
        available=is_available(
            entry, gathered.streams.keys(), gathered.progress, gathered.kept
        ),
        downloading=min(int(min(loading) * 100 + 1e-6), 99) if loading else None,
        watched=entry.watched,
        found=entry.found is not None,
        wishlist=entry.wishlist,
        unopened=bool(entry.hashes) and entry.unopened,
        new_episodes=any(h in gathered.fresh for h in owned),
        problem=next(iter(problems.values()), None),
        kind=kind_of(entry),
    )


def kind_of(entry: Entry) -> WallKind | None:
    """Тип твору; тайтл без твору типу не має."""
    match entry.work.kind if entry.work else None:
        case "movie":
            return "movie"
        case "tv":
            return "tv"
        case _:
            return None


def period_of(year: int | None) -> WallPeriod | None:
    """Період виходу: 2019 → `2010s`, 2020 → `from2020`, 1999 → `before2000`; без року — нічого."""
    if year is None:
        return None
    if year >= _FROM_2020:
        return "from2020"
    if year >= _FROM_2010:
        return "2010s"
    if year >= _FROM_2000:
        return "2000s"
    return "before2000"


def availability_of(item: WallItem) -> WallAvailability:
    """Готове до перегляду, качається без проблеми, є проблема чи нічого з цього."""
    if item.available:
        return "ready"
    if item.problem is not None:
        return "problem"
    if item.downloading is not None:
        return "downloading"
    return "unavailable"


def work_main_genres(work: WallWork | None) -> frozenset[str]:
    """Основні жанри твору; твір без жанрів чи без основного — порожньо."""
    if work is None:
        return frozenset()
    return frozenset(main for exact in work.genres for main in main_genres(exact))


def passes_quick(quick: WallQuick, item: WallItem) -> bool:
    match quick:
        case "unwatched":
            return not item.watched
        case "new_episodes":
            return item.new_episodes


def title_key(title: str) -> tuple[tuple[int, int], ...]:
    """Ключ назви: спершу цифри й знаки, потім українська абетка (Г, Ґ, Д … И, І, Ї, Й), потім решта."""
    key: list[tuple[int, int]] = []
    for char in title.casefold():
        if char in _APOSTROPHES:
            continue
        if (index := _ALPHABET.find(char)) >= 0:
            key.append((1, index))
        elif char.isalpha():
            key.append((2, ord(char)))
        else:
            key.append((0, ord(char)))
    return tuple(key)


def _newest_first(moment: datetime | None) -> tuple[bool, float]:
    """Без значення — в кінці, решта — найновіші першими."""
    return moment is None, -(moment.timestamp() if moment else 0.0)


def relevance_tier(item: WallItem) -> int:
    """З новими серіями, нові, інші доступні, переглянуті, решта (недоступні)."""
    if item.new_episodes:
        return 0
    if item.unopened:
        return 1
    if item.available:
        return 2
    if item.watched:
        return 3
    return 4


def sort_key(sort: WallSort, entry: Entry, item: WallItem) -> tuple[object, ...]:
    """Ключ порядку; останній — `id`, тож порції за будь-якого порядку не повторюються й не губляться."""
    match sort:
        case "relevance":
            return (relevance_tier(item), *_newest_first(entry.moment), item.id)
        case "added":
            return (*_newest_first(entry.added_at), item.id)
        case "title":
            return (title_key(item.title), item.id)
        case "year":
            return (item.year is None, -(item.year or 0), item.id)
        case "last_played":
            return (*_newest_first(entry.played_at), item.id)


def matches(entry: Entry, words: list[str]) -> bool:
    """Кожне слово запиту є в назві, оригінальній назві чи році (без урахування регістру)."""
    names = [entry.title, str(entry.year or "")]
    if entry.work is not None:
        names.append(entry.work.other_title)
    if entry.found is not None:
        names += [entry.found.ua, entry.found.en, entry.found.name]
    text = " ".join(names).casefold()
    return all(word in text for word in words)


def is_series(entry: Entry) -> bool:
    if entry.work is not None:
        return entry.work.kind == "tv"
    if entry.found is not None and entry.found.kind == "tv":
        return True
    return entry.played_season is not None


def passes(view: WallFilter, entry: Entry, item: WallItem) -> bool:
    match view:
        case "tv":
            return item.available
        case "series":
            return is_series(entry)
        case "watched":
            return item.watched
        case "downloading":
            return item.downloading is not None
        case "all":
            return True


def poster_of(entry: Entry, suffix: str) -> str | None:
    """Копія постера твору; нема її — постер із листа очікування; нема й його — `None`."""
    if entry.work is not None and entry.work.has_poster:
        return f"/works/{entry.work.id}/poster{suffix}"
    if entry.found is not None and entry.found.poster:
        return f"/board/waitlist/{entry.found.id.hex}/poster"
    return None
