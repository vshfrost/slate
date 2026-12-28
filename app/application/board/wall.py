"""Стіна борди: усе, що є в slate, один тайтл — одна картка, новіші першими.

Джерела: додавання й перегляди з бази, торенти TorrServer і qBittorrent. Додане поза slate (торент без
запису в журналі) теж на стіні, без дати, тож стоїть першим. Тимчасовий торент перевірки й чужа категорія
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
from application.ports.wall import WallUnitOfWork, WallWork
from domain.releases.ownership import CHECK_TITLE, DOWNLOAD_CATEGORY
from domain.viewing.authorship import plain_name
from domain.works.release_head import release_head

TORRSERVER: Final = "torrserver"
QBITTORRENT: Final = "qbittorrent"

# Фільтри стіни: tv — «На телевізорі», all — «Усе додане» (вся стіна), series — «Серіали»,
# watched — «Переглянуте», downloading — «Скачуються».
WallFilter = Literal["tv", "all", "series", "watched", "downloading"]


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
    # Роздачі, чиї додавання всі замінені новішими: на телевізорі їх нема, хоч торент ще може бути.
    replaced: set[str] = field(default_factory=set)
    watched: bool = False
    found: WaitEntry | None = None  # запис листа з роздачами, що чекає рішення
    wishlist: bool = False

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
    unavailable: list[str]


@dataclass(frozen=True, kw_only=True)
class BuildWall:
    uow: Callable[[], WallUnitOfWork]
    streamer: TorrentStreamer
    downloads: Downloads

    async def execute(
        self,
        *,
        offset: int,
        limit: int,
        query: str = "",
        view: WallFilter = "all",
    ) -> WallPage:
        """Стіна частиною. `query` — слова в назвах і році, `view` — фільтр; діють разом, до `offset` і `limit`."""
        gathered = await self.gather()
        words = query.casefold().split()
        shown = [
            (entry, item)
            for entry in gathered.entries
            if matches(entry, words)
            for item in [
                wall_item(
                    entry, gathered.streams.keys(), gathered.progress, gathered.kept
                )
            ]
            if passes(view, entry, item)
        ]
        return WallPage(
            items=[item for _, item in shown[offset : offset + limit]],
            total=len(shown),
            unavailable=gathered.unavailable,
        )

    async def gather(self) -> Gathered:
        async with self.uow() as tx:
            works = await tx.wall.works()
            additions = await tx.wall.additions()
            played = await tx.wall.played()
            kept = await tx.wall.kept()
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
            entry.hashes.add(addition.info_hash.lower())
            entry.added_at = max(entry.added_at or addition.added_at, addition.added_at)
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

        ordered = sorted(
            entries.all(),
            key=lambda e: (
                e.moment is not None,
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


def wall_item(
    entry: Entry,
    streams: Collection[str],
    progress: dict[str, float],
    kept: Collection[str] = (),
) -> WallItem:
    owned = entry.hashes - entry.replaced
    loading = [progress[h] for h in owned if h in progress and progress[h] < 1]
    available = (
        any(h in streams for h in owned)
        or any(progress.get(h, 0) >= 1 for h in owned)
        or any(h in kept for h in owned)
    )
    return WallItem(
        id=title_id(entry),
        title=entry.title,
        year=entry.year,
        poster=poster_of(entry, "?size=small"),
        available=available,
        downloading=min(int(min(loading) * 100 + 1e-6), 99) if loading else None,
        watched=entry.watched,
        found=entry.found is not None,
        wishlist=entry.wishlist,
    )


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
