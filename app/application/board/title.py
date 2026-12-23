"""Повна картка тайтла: роздачі з даними файлу й історія додавань.

Тайтл той самий, що на стіні (`application/board/wall.py`), id теж. Невідоме — `None`, порожній перелік — `[]`.
Роздача — один hash: повторні додавання не множать роздачі, а додають рядки історії.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal

from application.board.wall import BuildWall, Entry, WallItem, title_id, wall_item
from application.ports.wall import WallRelease, WallSeries, WallUnitOfWork
from domain.releases.file_facts import AudioFacts, SubtitleFacts, VideoFacts
from domain.shared.errors import NotFound

Origin = Literal["slate", "outside", "watched"]
POSTER: Final = "/works/{}/poster"


@dataclass(frozen=True, slots=True)
class SeriesState:
    """Сезон під стеженням slate: скільки серій є, скільки нових і чи роздача не оновлюється."""

    season: int
    have: int
    total: int
    new: int
    stale: bool


@dataclass(frozen=True, slots=True)
class LastPlayed:
    at: datetime
    season: int | None  # серіал: сезон найновішого перегляду
    episode: int | None  # серіал: остання додивлена серія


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


@dataclass(frozen=True, slots=True)
class HistoryItem:
    at: datetime
    who: str | None
    channel: str | None
    method: Literal["stream", "download"]


@dataclass(frozen=True, slots=True)
class TitleCard:
    item: WallItem
    poster: str | None
    origin: Origin
    unavailable: list[str]
    releases: list[Release]
    history: list[HistoryItem]
    running: bool  # серіал ще виходить за TVmaze; невідомо чи завершений — `False`
    last_played: LastPlayed | None


def _series(watch: WallSeries | None) -> SeriesState | None:
    if watch is None:
        return None
    return SeriesState(
        season=watch.season,
        have=watch.have,
        total=watch.total,
        new=watch.new,
        stale=watch.stale,
    )


def _release(latest: WallRelease, watch: WallSeries | None) -> Release:
    file = latest.file
    audio = None if file is None else list(file.audio)
    languages = (
        None
        if audio is None
        else list(dict.fromkeys(t.language for t in audio if t.language))
    )
    return Release(
        id=latest.info_hash,
        name=latest.title,
        quality=latest.quality or None,
        audio_languages=languages,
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
        series=_series(watch),
    )


def _outside(info_hash: str, name: str, watch: WallSeries | None) -> Release:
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
        series=_series(watch),
    )


@dataclass(frozen=True, kw_only=True)
class BuildTitle:
    uow: Callable[[], WallUnitOfWork]
    wall: BuildWall

    async def execute(self, wanted: str) -> TitleCard:
        gathered = await self.wall.gather()
        entry = next((e for e in gathered.entries if title_id(e) == wanted), None)
        if entry is None:
            raise NotFound("Тайтла нема")
        async with self.uow() as tx:
            additions = await tx.wall.releases(entry.hashes)
            watches = {w.info_hash: w for w in await tx.wall.series(entry.hashes)}
        by_hash: dict[str, WallRelease] = {}
        for (
            addition
        ) in additions:  # новіші першими: перше додавання роздачі — найновіше
            by_hash.setdefault(addition.info_hash, addition)
        releases = [
            _release(latest, watches.get(latest.info_hash))
            for latest in by_hash.values()
        ]
        releases += [
            _outside(
                info_hash, gathered.outside.get(info_hash, ""), watches.get(info_hash)
            )
            for info_hash in sorted(entry.hashes - by_hash.keys())
        ]
        return TitleCard(
            item=wall_item(entry, gathered.streams.keys(), gathered.progress),
            poster=_poster(entry),
            origin=_origin(entry, additions),
            unavailable=gathered.unavailable,
            releases=releases,
            history=[
                HistoryItem(
                    at=a.added_at,
                    who=a.who or None,
                    channel=a.channel,
                    method="download" if a.downloaded else "stream",
                )
                for a in additions
            ],
            running=entry.work is not None and entry.work.running is True,
            last_played=_last_played(entry),
        )


def _last_played(entry: Entry) -> LastPlayed | None:
    if entry.played_at is None:
        return None
    return LastPlayed(
        at=entry.played_at, season=entry.played_season, episode=entry.played_episode
    )


def _poster(entry: Entry) -> str | None:
    work = entry.work
    return POSTER.format(work.id) if work is not None and work.has_poster else None


def _origin(entry: Entry, additions: list[WallRelease]) -> Origin:
    if additions:
        return "slate"
    return "outside" if entry.hashes else "watched"
