"""Стіна борди: усе, що є в slate, один тайтл — одна картка, новіші першими.

Джерела: додавання й перегляди з бази, торенти TorrServer і qBittorrent. Додане поза slate (торент без
запису в журналі) теж на стіні, без дати, тож стоїть першим. Тимчасовий торент перевірки й чужа категорія
qBittorrent не показуються. Недоступне джерело не ламає стіну: збій називається у відповіді.
"""

import hashlib
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import datetime
from typing import Final
from uuid import UUID

from application.ports.torrents import (
    Downloads,
    DownloadTorrent,
    TorrentStreamer,
    TorrentsUnavailable,
)
from application.ports.wall import WallUnitOfWork, WallWork
from domain.releases.ownership import CHECK_TITLE, DOWNLOAD_CATEGORY
from domain.viewing.authorship import plain_name
from domain.works.release_head import release_head

TORRSERVER: Final = "torrserver"
QBITTORRENT: Final = "qbittorrent"


@dataclass(frozen=True, slots=True)
class WallItem:
    id: str
    title: str
    year: int | None
    poster: str | None
    available: bool
    downloading: int | None  # відсоток 0..99 найповільнішої роздачі, що качається
    watched: bool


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
    hashes: set[str] = field(default_factory=set)
    watched: bool = False

    @property
    def moment(self) -> datetime | None:
        return self.added_at or self.played_at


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

    async def execute(self, *, offset: int, limit: int) -> WallPage:
        gathered = await self.gather()
        page = gathered.entries[offset : offset + limit]
        return WallPage(
            items=[
                wall_item(e, gathered.streams.keys(), gathered.progress, gathered.kept)
                for e in page
            ],
            total=len(gathered.entries),
            unavailable=gathered.unavailable,
        )

    async def gather(self) -> Gathered:
        async with self.uow() as tx:
            works = await tx.wall.works()
            additions = await tx.wall.additions()
            played = await tx.wall.played()
            kept = await tx.wall.kept()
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
        for addition in additions:
            entry = entries.of(addition.work_id, addition.title, None, release=True)
            entry.hashes.add(addition.info_hash.lower())
            entry.added_at = max(entry.added_at or addition.added_at, addition.added_at)
        for record in played:
            entry = entries.of(record.work_id, record.title, record.year, release=False)
            entry.watched = True
            if entry.played_at is None or record.played_at >= entry.played_at:
                entry.played_at = record.played_at
                entry.played_season = record.season
                entry.played_episode = record.last_episode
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
        for work in works:
            for name in (work.title, work.other_title):
                if plain := plain_name(name):
                    self._by_name.setdefault(plain, work)

    def all(self) -> list[Entry]:
        return list(self._by_key.values())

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
    owned = entry.hashes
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
        poster=f"/works/{entry.work.id}/poster?size=small"
        if entry.work and entry.work.has_poster
        else None,
        available=available,
        downloading=min(int(min(loading) * 100 + 1e-6), 99) if loading else None,
        watched=entry.watched,
    )
