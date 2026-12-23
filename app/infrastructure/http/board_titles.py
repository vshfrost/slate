"""`GET /board/titles`: стіна тайтлів частинами (`limit`, `offset`); `GET /board/titles/<id>`: повна картка."""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from pydantic import BaseModel

from application.board.play import BuildPlay
from application.board.title import BuildTitle, HistoryItem, Release, TitleCard
from application.board.wall import BuildWall, WallItem
from domain.releases.file_facts import AudioFacts, SubtitleFacts, VideoFacts

DEFAULT_LIMIT = 48
MAX_LIMIT = 200


class PlayBody(BaseModel):
    """Що з кнопкою «Відтворити»: `ready` — є посилання; решта — кнопка неактивна з поясненням."""

    state: Literal["ready", "not_on_tv", "not_seen", "jellyfin_down"]
    url: str | None  # сторінка тайтла у Jellyfin; лише для `ready`
    transcode: Literal["no", "yes", "unknown"]  # лише для `ready`
    reasons: list[str]  # чому потрібне перекодування, людськими словами


class WallItemBody(BaseModel):
    id: str
    title: str
    year: int | None
    poster: str | None  # мала копія постера slate; `None` — нема
    available: bool
    downloading: int | None  # відсоток; `None` — не скачується
    watched: bool


class WallBody(BaseModel):
    items: list[WallItemBody]
    total: int
    unavailable: list[str]  # `torrserver`, `qbittorrent`: джерела, що не відповіли


class VideoBody(BaseModel):
    codec: str | None
    width: int | None
    height: int | None
    hdr: str | None
    frame_rate: float | None
    bitrate: int | None  # біт/с


class AudioBody(BaseModel):
    language: str | None
    codec: str | None
    channels: int | None
    bitrate: int | None  # біт/с
    title: str | None
    spatial: str | None  # «Dolby Atmos», «DTS:X»


class SubtitleBody(BaseModel):
    language: str | None
    format: str | None
    title: str | None


class ReleaseBody(BaseModel):
    """Роздача тайтла й дані її файлу; `null` — невідомо, `[]` — перевірено, нічого нема."""

    id: str
    name: str
    quality: str | None
    audio_languages: list[str] | None
    video: VideoBody | None
    audio: list[AudioBody] | None
    subtitles: list[SubtitleBody] | None
    duration: float | None  # секунд
    size: int | None  # байт
    release_name: str | None  # назва на трекері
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
    remux: str | None  # done, clean, skipped, failed


class HistoryBody(BaseModel):
    at: datetime
    who: str | None
    channel: str | None  # board, telegram, notificator
    method: Literal["stream", "download"]


class TitleBody(BaseModel):
    id: str
    title: str
    year: int | None
    poster: str | None  # повна копія slate; `None` — нема
    available: bool
    downloading: int | None
    watched: bool
    origin: Literal["slate", "outside", "watched"]
    unavailable: list[str]
    releases: list[ReleaseBody]
    history: list[HistoryBody]
    info_url: str  # сторінка твору в TMDB українською чи пошук за назвою


def _video(video: VideoFacts) -> VideoBody:
    return VideoBody(**asdict(video))


def _audio(track: AudioFacts) -> AudioBody:
    return AudioBody(**asdict(track))


def _subtitle(track: SubtitleFacts) -> SubtitleBody:
    return SubtitleBody(**asdict(track))


def _release(release: Release) -> ReleaseBody:
    fields = {
        name: getattr(release, name)
        for name in ReleaseBody.model_fields
        if name not in {"video", "audio", "subtitles"}
    }
    return ReleaseBody(
        **fields,
        video=None if release.video is None else _video(release.video),
        audio=None if release.audio is None else [_audio(t) for t in release.audio],
        subtitles=None
        if release.subtitles is None
        else [_subtitle(t) for t in release.subtitles],
    )


def _history(item: HistoryItem) -> HistoryBody:
    return HistoryBody(
        at=item.at, who=item.who, channel=item.channel, method=item.method
    )


def _title(card: TitleCard) -> TitleBody:
    item = card.item
    return TitleBody(
        id=item.id,
        title=item.title,
        year=item.year,
        poster=card.poster,
        available=item.available,
        downloading=item.downloading,
        watched=item.watched,
        origin=card.origin,
        unavailable=card.unavailable,
        releases=[_release(r) for r in card.releases],
        history=[_history(h) for h in card.history],
        info_url=card.info_url,
    )


def _body(item: WallItem) -> WallItemBody:
    return WallItemBody(
        id=item.id,
        title=item.title,
        year=item.year,
        poster=item.poster,
        available=item.available,
        downloading=item.downloading,
        watched=item.watched,
    )


def _jellyfin_url(request: Request, port: int) -> str:
    """Jellyfin стоїть на тому ж хості, що й борда, на своєму порту: людина входить у нього за цією адресою."""
    host = request.url.hostname or ""
    host = f"[{host}]" if ":" in host else host
    return f"{request.url.scheme}://{host}:{port}"


def install_board_titles(
    app: FastAPI,
    *,
    wall: BuildWall,
    title: BuildTitle,
    play: BuildPlay,
    jellyfin_port: int,
) -> None:
    router = APIRouter(tags=["board"])

    @router.get("/board/titles", response_model=WallBody)
    async def titles(
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> WallBody:
        page = await wall.execute(offset=offset, limit=limit)
        return WallBody(
            items=[_body(item) for item in page.items],
            total=page.total,
            unavailable=page.unavailable,
        )

    @router.get("/board/titles/{title_id}", response_model=TitleBody)
    async def card(title_id: str) -> TitleBody:
        return _title(await title.execute(title_id))

    @router.get("/board/titles/{title_id}/play", response_model=PlayBody)
    async def play_card(
        title_id: str, request: Request, release: Annotated[str, Query()]
    ) -> PlayBody:
        result = await play.execute(
            title_id, release, jellyfin_url=_jellyfin_url(request, jellyfin_port)
        )
        return PlayBody(
            state=result.state,
            url=result.url,
            transcode=result.transcode,
            reasons=result.reasons,
        )

    app.include_router(router)
