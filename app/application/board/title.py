"""Повна картка тайтла: роздачі з даними файлу й історія додавань.

Тайтл той самий, що на стіні (`application/board/wall.py`), id теж. Невідоме — `None`, порожній перелік — `[]`.
Роздача — один hash: повторні додавання не множать роздачі, а додають рядки історії. Без hash (перенесені зі
старого агента) роздача — та сама назва на трекері, трекер, якість і розмір.
"""

import hashlib
from collections.abc import Callable
from dataclasses import astuple, dataclass, field, replace
from datetime import datetime, timedelta
from typing import Literal, Protocol

from application.board.note import NotesWorld
from application.board.wall import (
    WAIT_PREFIX,
    BuildWall,
    Entry,
    WallItem,
    poster_of,
    title_id,
    wall_item,
)
from application.ports.clock import Clock
from application.ports.media import CardCatalog, CatalogUnavailable
from application.ports.notes import TitleNote
from application.ports.remux import RemuxUnitOfWork
from application.ports.torrents import DownloadTorrent
from application.ports.viewing import SeasonProgress
from application.ports.waitlist import WaitEntry, WaitlistUnitOfWork
from application.ports.wall import WallPlay, WallRelease, WallSeries
from application.ports.works import WorksUnitOfWork
from application.search.board_view import SearchView, view_of
from application.search.owned import Owned
from application.search.trackers import is_disabled
from application.series.progress import COMPLETE, NO_LINK, refusal
from application.settings.desk import CurrentSettings
from domain.releases.download_problem import Problem
from domain.releases.file_facts import AudioFacts, SubtitleFacts, VideoFacts
from domain.releases.seasons import season_of
from domain.shared.errors import NotFound
from domain.works.links import tmdb_url
from domain.works.work import Work

Origin = Literal["slate", "outside", "watched", "found"]

# Скільки збережені дані каталогу вважаються свіжими: серіал може отримати сезон, Wikidata — жанри.
CARD_DETAILS_TTL = timedelta(days=1)


class TitleWorld(NotesWorld, WorksUnitOfWork, WaitlistUnitOfWork, Protocol):
    """Нотатки, стіна, твори й лист очікування в одній транзакції."""


@dataclass(frozen=True, slots=True)
class SeriesState:
    """Сезон активної роздачі: скільки серій є, чи стежимо за ним і чи можна ввімкнути стеження.

    `total` `None` — скільки серій має бути, невідомо. `reason` — чому стеження не ввімкнути
    (`magnet`, `own_torrent`, `complete`, `total_unknown`, `no_link`, `replaced`).
    """

    season: int
    have: int
    total: int | None
    new: int
    stale: bool
    watching: bool = False
    can_watch: bool = False
    reason: str | None = None
    paused: bool = False  # стежимо, а трекер роздачі вимкнено: перевірки стоять


@dataclass(frozen=True, slots=True)
class LastPlayed:
    at: datetime
    season: int | None  # серіал: сезон найновішого перегляду
    episode: int | None  # серіал: остання додивлена серія


@dataclass(frozen=True, slots=True)
class PlayVersion:
    """Роздача, яку дивилися, як її бачили в мить перегляду."""

    hash: str
    name: str
    quality: str
    method: Literal["stream", "download"]
    replaced: bool  # тепер її на телевізорі нема


@dataclass(frozen=True, slots=True)
class PlayView:
    at: datetime
    season: int | None  # серіал: сезон перегляду
    episode: int | None  # серіал: серія; None — фільм чи серія невідома


@dataclass(frozen=True, slots=True)
class PlayGroup:
    """Перегляди однієї версії, найновіші першими; `version` `None` — «Версія невідома»."""

    version: PlayVersion | None
    views: list[PlayView]


@dataclass(frozen=True, slots=True)
class DownloadState:
    """Скачування slate у qBittorrent: живі дані, не з журналу."""

    percent: int  # 0..100; 99 — ще не скачано
    speed: int  # байт/с
    eta: int | None  # секунд; None — невідомо
    remux: str | None  # стан авторемуксу; None — ще нема
    problem: Problem | None = (
        None  # скачування зупинилось: помилка, нема файлів, зависло
    )


@dataclass(frozen=True, slots=True)
class Release:
    id: str  # hash
    name: str
    quality: str | None
    audio_languages: list[str] | None
    video: VideoFacts | None
    audio: list[AudioFacts] | None
    subtitles: list[SubtitleFacts] | None
    duration: float | None
    size: int | None
    release_name: str | None
    tracker: str | None
    hash: str
    seeders: int | None
    leechers: int | None
    advice: str | None
    check: str | None
    peak_mbps: float | None
    average_mbps: float | None
    download_seconds: float | None
    download_complete: bool | None
    remux: str | None
    series: SeriesState | None
    streaming: bool = False  # торент є в TorrServer
    kept: bool = False  # торент прибрано, файли лишились у Jellyfin
    replaced: bool = False  # стрім замінено новішою роздачею
    download: DownloadState | None = None


@dataclass(frozen=True, slots=True)
class HistoryRelease:
    """Роздача, яку додали записом історії."""

    name: str | None  # назва на трекері
    quality: str | None
    size: int | None
    tracker: str | None
    seeders: int | None  # на мить цього додавання
    audio_languages: list[str] | None


@dataclass(frozen=True, slots=True)
class HistoryItem:
    at: datetime
    who: str | None
    channel: str | None
    method: Literal["stream", "download"]
    release: HistoryRelease | None  # `None` — про роздачу нічого не відомо


@dataclass(frozen=True, slots=True)
class FoundRow:
    """Роздача зі знайденого: за номером її додають."""

    n: int
    quality: str
    ua: bool
    size: int
    seeders: int | None


@dataclass(frozen=True, slots=True)
class Found:
    """Знайдене з листа очікування: що запропоновано й чий це запис.

    `search` — повна видача перевірки, така сама, як віддав би звичайний пошук цього твору; номери роздач у ній —
    ті, за якими їх додають. `None` — пропозиція зроблена до того, як видачу стали зберігати: лише `rows`.
    """

    id: str
    rows: list[FoundRow]
    search: SearchView | None = None


@dataclass(frozen=True, slots=True)
class TitleWait:
    """Запис автопошуку цього тайтла: `found` — знайшлися роздачі й людина ще не вирішила."""

    id: str
    season: int | None
    state: Literal["waiting", "found"]
    stage: Literal["waiting", "adding", "better", "error"]


@dataclass(frozen=True, slots=True)
class TitleCard:
    item: WallItem
    poster: str | None
    origin: Origin
    found: Found | None
    unavailable: list[str]
    releases: list[Release]
    history: list[HistoryItem]
    running: bool  # серіал ще виходить за TVmaze; невідомо чи завершений — `False`
    last_played: LastPlayed | None
    note: TitleNote
    plays: list[PlayGroup] = field(default_factory=list)
    info_url: str = ""
    tmdb_id: int | None = None
    tmdb_exact: bool = False  # `info_url` веде на сам тайтл, а не на пошук за назвою
    waits: list[TitleWait] = field(default_factory=list)  # записи автопошуку тайтла
    # Сезони серіалу, що мають активну, не замінену версію, за зростанням.
    active_seasons: list[int] = field(default_factory=list)
    kind: Literal["movie", "tv"] | None = None  # `None` — твору нема
    overview: str | None = None  # український опис, а де його нема, англійський
    genres: list[str] | None = None  # англійською, без перекладу
    runtime_min: int | None = None  # фільм
    seasons: int | None = None  # серіал


def _series(
    watch: WallSeries | None,
    progress: SeasonProgress | None,
    off: frozenset[str],
    downloaded: bool = False,
) -> SeriesState | None:
    """Стан сезону активної роздачі; `None` — про серії нічого не відомо."""
    if watch is not None:
        if watch.enabled:
            return SeriesState(
                season=watch.season,
                have=watch.have,
                total=watch.total,
                new=watch.new,
                stale=watch.stale,
                watching=True,
                paused=is_disabled(watch.tracker, off),
            )
        reason = watch.off_reason or (
            COMPLETE
            if watch.have >= watch.total
            else None
            if watch.updatable
            else NO_LINK
        )
        return SeriesState(
            season=watch.season,
            have=watch.have,
            total=watch.total,
            new=watch.new,
            stale=watch.stale,
            can_watch=reason is None,
            reason=reason,
        )
    if progress is None:
        return None
    # Стрім без запису стеження не вмикається: теки `.strm` за ним ми вже не знаємо.
    reason = refusal(progress) or (None if downloaded else NO_LINK)
    return SeriesState(
        season=progress.season,
        have=progress.have,
        total=progress.total,
        new=0,
        stale=False,
        can_watch=reason is None,
        reason=reason,
    )


def _unhashed_id(release: WallRelease) -> str:
    """Id у картці для роздачі без hash: однаковий для повторних її додавань."""
    parts = (
        release.original_title or release.title,
        release.tracker,
        release.quality,
        release.release_size,
    )
    key = "\n".join(str(part) for part in parts)
    return "r-" + hashlib.sha256(key.encode()).hexdigest()[:16]


def _tracks(release: WallRelease) -> list[AudioFacts] | None:
    """Доріжки з даних файлу; без них — по одній на кожну відому мову."""
    if release.file is not None:
        return list(release.file.audio)
    if release.audio_languages is None:
        return None
    return [AudioFacts(language=code) for code in release.audio_languages]


def _languages(release: WallRelease) -> list[str] | None:
    audio = _tracks(release)
    if audio is None:
        return None
    return list(dict.fromkeys(t.language for t in audio if t.language))


def _key(release: WallRelease) -> str:
    return release.info_hash or _unhashed_id(release)


def _history(additions: list[WallRelease]) -> list[HistoryItem]:
    """Рядки історії. Назва, якість, розмір, трекер і мови — властивості роздачі: чого бракує запису, беруться з
    іншого її додавання, найновішого з відомим. Сіди — свої в кожного запису.
    """
    known: dict[str, HistoryRelease] = {}
    for a in additions:
        seen = known.get(_key(a)) or HistoryRelease(None, None, None, None, None, None)
        known[_key(a)] = HistoryRelease(
            name=seen.name or a.original_title or None,
            quality=seen.quality or a.quality or None,
            size=seen.size or a.release_size or None,
            tracker=seen.tracker or a.tracker or None,
            seeders=None,
            audio_languages=seen.audio_languages or _languages(a) or None,
        )
    history = []
    for a in additions:
        release = replace(known[_key(a)], seeders=a.seeders)
        history.append(
            HistoryItem(
                at=a.added_at,
                who=a.who or None,
                channel=a.channel,
                method="download" if a.downloaded else "stream",
                release=None
                if all(value is None for value in astuple(release))
                else release,
            )
        )
    return history


def _release(
    latest: WallRelease,
    watch: WallSeries | None,
    off: frozenset[str],
    release_id: str | None = None,  # `None` — hash
) -> Release:
    file = latest.file
    audio = _tracks(latest)
    return Release(
        id=release_id or latest.info_hash,
        name=latest.title,
        quality=latest.quality or None,
        audio_languages=_languages(latest),
        video=None if file is None else file.video,
        audio=audio,
        subtitles=None if file is None else list(file.subtitles),
        duration=None if file is None else file.duration,
        size=latest.release_size,
        release_name=latest.original_title,
        tracker=latest.tracker or None,
        hash=latest.info_hash,
        seeders=latest.seeders,
        leechers=latest.leechers,
        advice=latest.advice,
        check=latest.check_verdict,
        peak_mbps=latest.peak_mbps,
        average_mbps=latest.average_mbps,
        download_seconds=latest.download_seconds,
        download_complete=latest.download_complete,
        remux=latest.remux_result,
        series=_series(watch, latest.progress, off, latest.downloaded),
    )


def _outside(
    info_hash: str, name: str, watch: WallSeries | None, off: frozenset[str]
) -> Release:
    """Торент, якого нема в журналі: відомі лише hash і назва."""
    return Release(
        id=info_hash,
        name=name or info_hash,
        quality=None,
        audio_languages=None,
        video=None,
        audio=None,
        subtitles=None,
        duration=None,
        size=None,
        release_name=None,
        tracker=None,
        hash=info_hash,
        seeders=None,
        leechers=None,
        advice=None,
        check=None,
        peak_mbps=None,
        average_mbps=None,
        download_seconds=None,
        download_complete=None,
        remux=None,
        series=_series(watch, None, off),
    )


@dataclass(frozen=True, kw_only=True)
class BuildTitle:
    uow: Callable[[], TitleWorld]
    wall: BuildWall
    remuxes: Callable[[], RemuxUnitOfWork] | None = None
    settings: CurrentSettings | None = None  # без нього вимкнених трекерів не знаємо
    catalog: CardCatalog | None = None
    clock: Clock | None = None

    async def execute(self, wanted: str) -> TitleCard:
        gathered = await self.wall.gather()
        entry = next((e for e in gathered.entries if _is(e, wanted)), None)
        if entry is None:
            raise NotFound("Тайтла нема")
        async with self.uow() as tx:
            additions = await tx.wall.releases(entry.hashes, entry.unhashed)
            watches = {w.info_hash: w for w in await tx.wall.series(entry.hashes)}
            note = await tx.notes.get(entry.key)
            plays = await tx.wall.plays(entry.played_ids)
            work = None if entry.work is None else await tx.works.get(entry.work.id)
            waits = _waits(entry, await tx.waitlist.all())
            # Відкриття картки знімає «ще не відкрито» для всіх; сповіщень це не стосується.
            await tx.wall.open(entry.hashes)
            await tx.commit()
        work = await self._with_details(work)
        by_hash: dict[str, WallRelease] = {}
        unhashed: dict[str, WallRelease] = {}
        for (
            addition
        ) in additions:  # новіші першими: перше додавання роздачі — найновіше
            if addition.info_hash:
                by_hash.setdefault(addition.info_hash, addition)
            else:
                unhashed.setdefault(_unhashed_id(addition), addition)
        off = (
            frozenset()
            if self.settings is None
            else (await self.settings.current()).disabled_trackers
        )
        releases = [
            _release(latest, watches.get(latest.info_hash), off)
            for latest in by_hash.values()
        ]
        releases += [
            _outside(
                info_hash,
                gathered.outside.get(info_hash, ""),
                watches.get(info_hash),
                off,
            )
            for info_hash in sorted(entry.hashes - by_hash.keys())
        ]
        # Без hash — наприкінці: першу роздачу борда вважає тією, що на телевізорі.
        releases += [
            _release(latest, None, off, release_id)
            for release_id, latest in unhashed.items()
        ]
        states = await self._remux_states(gathered.torrents)
        releases = [
            replace(
                r,
                replaced=r.hash in entry.replaced,
                # Замінена роздача серій не показує: лічильник стосується активної.
                series=None if r.hash in entry.replaced else r.series,
                streaming=r.hash in gathered.streams and r.hash not in entry.replaced,
                kept=r.hash in gathered.kept,
                download=_download(gathered.torrents.get(r.hash), states),
            )
            for r in releases
        ]
        return TitleCard(
            item=wall_item(entry, gathered),
            poster=_poster(entry),
            origin=_origin(entry, additions),
            found=_found(entry),
            unavailable=gathered.unavailable,
            releases=releases,
            history=_history(additions),
            info_url=_info_url(entry),
            tmdb_id=entry.work.tmdb_id if entry.work else None,
            tmdb_exact=entry.work is not None and entry.work.tmdb_id is not None,
            waits=waits,
            active_seasons=_active_seasons(entry, releases),
            kind=None if work is None else work.kind,
            overview=(work.overview or None) if work else None,
            genres=None if work is None or work.genres is None else list(work.genres),
            runtime_min=None if work is None else work.runtime_min,
            seasons=None if work is None else work.seasons,
            running=entry.work is not None and entry.work.running is True,
            last_played=_last_played(entry),
            note=note,
            plays=_play_groups(plays),
        )

    async def _with_details(self, work: Work | None) -> Work | None:
        """Твір зі свіжими даними каталогу; каталог мовчить чи не знає тайтл — те, що збережено."""
        if work is None or self.catalog is None or self.clock is None:
            return work
        now = self.clock.now()
        if work.tmdb_id is None or (
            work.card_details_at is not None
            and now - work.card_details_at < CARD_DETAILS_TTL
        ):
            return work
        try:
            found = await self.catalog.card_details(work.tmdb_id, work.kind)
        except CatalogUnavailable:
            return work
        if found is None:
            return work
        async with self.uow() as tx:
            await tx.works.set_card_details(work.id, found, now)
            await tx.commit()
        return replace(
            work,
            overview=found.overview or work.overview,
            genres=None if found.genres is None else tuple(found.genres),
            runtime_min=found.runtime_min,
            seasons=found.seasons,
            card_details_at=now,
        )

    async def _remux_states(
        self, torrents: dict[str, DownloadTorrent]
    ) -> dict[str, str]:
        """hash (нижній регістр) → стан авторемуксу скачаних."""
        if self.remuxes is None or not torrents:
            return {}
        async with self.remuxes() as tx:
            found = await tx.remuxes.of([t.info_hash for t in torrents.values()])
        return {h.lower(): remux.state.value for h, remux in found.items()}


def _download(
    torrent: DownloadTorrent | None, remuxes: dict[str, str]
) -> DownloadState | None:
    if torrent is None:
        return None
    done = torrent.progress >= 1
    return DownloadState(
        percent=100 if done else min(int(torrent.progress * 100 + 1e-6), 99),
        speed=torrent.speed,
        eta=torrent.eta,
        remux=remuxes.get(torrent.info_hash.lower()),
        problem=torrent.problem,
    )


def _waits(entry: Entry, waiting: list[WaitEntry]) -> list[TitleWait]:
    """Записи автопошуку твору цього тайтла; тайтл без твору записів не має."""
    work = entry.work
    if work is None or work.tmdb_id is None:
        return []
    return [
        TitleWait(
            id=wait.id.hex,
            season=wait.season,
            state="found" if wait.found else "waiting",
            stage=wait.stage,
        )
        for wait in waiting
        if (wait.kind, wait.tmdb_id) == (work.kind, work.tmdb_id)
    ]


def _active_seasons(entry: Entry, releases: list[Release]) -> list[int]:
    """Номери сезонів серіалу, що мають незамінену версію; фільм сезонів не має."""
    if entry.work is None or entry.work.kind != "tv":
        return []
    return sorted({season_of(r.name) for r in releases if not r.replaced})


def _play_groups(plays: list[WallPlay]) -> list[PlayGroup]:
    """Перегляди за версіями; групи й перегляди в них — найновіші першими, невідома версія — окрема група."""
    groups: dict[tuple[str, bool] | None, list[WallPlay]] = {}
    for play in sorted(plays, key=lambda p: (p.at, p.episode or 0), reverse=True):
        version = play.version
        key = None if version is None else (version.info_hash, version.downloaded)
        groups.setdefault(key, []).append(play)
    return [
        PlayGroup(
            version=None
            if (version := items[0].version) is None
            else PlayVersion(
                hash=version.info_hash,
                name=version.name,
                quality=version.quality,
                method="download" if version.downloaded else "stream",
                replaced=version.replaced,
            ),
            views=[
                PlayView(at=p.at, season=p.season, episode=p.episode) for p in items
            ],
        )
        for items in groups.values()
    ]


def _last_played(entry: Entry) -> LastPlayed | None:
    if entry.played_at is None:
        return None
    return LastPlayed(
        at=entry.played_at, season=entry.played_season, episode=entry.played_episode
    )


def _info_url(entry: Entry) -> str:
    work = entry.work
    if work is None:
        return tmdb_url(None, None, entry.title)
    kind: Literal["movie", "tv"] = "tv" if work.kind == "tv" else "movie"
    return tmdb_url(kind, work.tmdb_id, entry.title)


def _poster(entry: Entry) -> str | None:
    return poster_of(entry, "")


def _is(entry: Entry, wanted: str) -> bool:
    """Адреса картки — id тайтла, а для знайденого ще й `w-<id запису листа>`: так веде сповіщення."""
    if title_id(entry) == wanted:
        return True
    return entry.found is not None and wanted == WAIT_PREFIX + entry.found.id.hex


def _found(entry: Entry) -> Found | None:
    wait = entry.found
    if wait is None or wait.offer is None:
        return None
    record = wait.offer.record
    return Found(
        id=wait.id.hex,
        search=None
        if record is None
        else view_of(record, status="ready", owned=Owned(frozenset(), {}), on_tv=False),
        rows=[
            FoundRow(
                n=n,
                quality=" ".join(p for p in (row.res, row.source, row.hdr) if p),
                ua=row.ua,
                size=row.size,
                seeders=None if row.seeders < 0 else row.seeders,
            )
            for n, row in enumerate(wait.offer.rows, 1)
        ],
    )


def _origin(entry: Entry, additions: list[WallRelease]) -> Origin:
    if additions:
        return "slate"
    if entry.hashes:
        return "outside"
    return "found" if entry.found is not None else "watched"
