"""`GET /board/titles`: стіна тайтлів частинами (`limit`, `offset`), звужена пошуком `q` і фільтром `filter`; `GET /board/titles/<id>`: повна картка.

Нотатка тайтла — одна, спільна: у картці й у `GET`/`PUT /board/titles/<id>/note`. `revision` — відбиток прочитаного:
`PUT` зі старою ревізією дістає 409 `note_changed`, людина перечитує нотатку й зберігає ще раз. Порожній текст стирає.
"""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Query, Request, Response
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from application.board.note import TitleNotes
from application.board.play import BuildPlay
from application.board.title import (
    BuildTitle,
    DownloadState,
    HistoryItem,
    Release,
    TitleCard,
)
from application.board.wall import (
    BuildWall,
    WallAvailability,
    WallFilter,
    WallItem,
    WallKind,
    WallPeriod,
    WallQuick,
    WallSort,
)
from application.ports.notes import TitleNote
from application.series.follow import FollowSeries
from domain.releases.file_facts import AudioFacts, SubtitleFacts, VideoFacts
from domain.works.genres import MAIN_GENRES
from infrastructure.http.board_searches import search_body

DEFAULT_LIMIT = 48
MAX_LIMIT = 200
MAX_QUERY = 200
MAX_NOTE = 4000


class PlayBody(BaseModel):
    """Що з кнопкою «Відтворити»: `ready` — є посилання; решта — кнопка неактивна з поясненням."""

    state: Literal["ready", "not_on_tv", "not_seen", "jellyfin_down"]
    url: str | None  # сторінка тайтла у Jellyfin; лише для `ready`
    transcode: Literal["no", "yes", "unknown"]  # лише для `ready`
    reasons: list[str]  # чому потрібне перекодування, людськими словами


class ProblemBody(BaseModel):
    """Чому скачування зупинилось: `error` — qBittorrent повідомив про помилку, `missing` — файли зникли, `stalled` — нема даних понад 30 хв."""

    kind: Literal["error", "missing", "stalled"]
    reason: str


class WallItemBody(BaseModel):
    id: str
    title: str
    year: int | None
    poster: str | None  # мала копія постера slate; `None` — нема
    available: bool
    downloading: int | None  # відсоток; `None` — не скачується
    watched: bool
    found: bool  # знайшлося з листа очікування й чекає рішення
    wishlist: bool  # додано з листа очікування
    unopened: bool = (
        False  # додано з Telegram чи листа очікування, картку ще не відкривали
    )
    new_episodes: bool = False  # є нові непереглянуті серії
    problem: ProblemBody | None = None  # скачування зупинилось: причина
    kind: WallKind | None = None  # `null` — тайтл без твору


class GenresBody(BaseModel):
    items: list[str]  # основні жанри колекції за абеткою


def _main_genre(value: str | None) -> str | None:
    if value is not None and value not in MAIN_GENRES:
        raise ValueError("невідомий основний жанр")
    return value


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


class SeriesBody(BaseModel):
    season: int
    have: int
    total: int | None  # `null` — скільки серій має бути, невідомо
    new: int  # нових непереглянутих серій
    stale: bool  # роздача не оновлюється
    watching: bool  # slate стежить за сезоном
    can_watch: bool  # стеження можна ввімкнути (`POST /board/releases/<hash>/watch`)
    reason: str | None  # чому не можна, чи чому вимкнено; `null` — можна
    paused: bool  # стежимо, а трекер вимкнено в налаштуваннях: перевірки призупинено


class DownloadBody(BaseModel):
    percent: int  # 0..100; 99 — ще не скачано
    speed: int  # байт/с
    eta: int | None  # секунд; `null` — невідомо
    remux: (
        str | None
    )  # waiting, analyzing, remuxing, deferred, done, clean, skipped, failed
    problem: (
        ProblemBody | None
    )  # `null` — усе гаразд; пауза, черга й перевірка — не проблема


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
    series: SeriesBody | None  # серії активної роздачі; `null` — невідомо чи замінена
    streaming: bool  # торент є в TorrServer
    kept: bool  # торент прибрано, файли лишились у Jellyfin
    replaced: bool  # стрім замінено новішою роздачею: на телевізорі її нема
    download: DownloadBody | None  # скачування slate у qBittorrent; `null` — нема


class HistoryReleaseBody(BaseModel):
    """Роздача, яку додали записом; `null` — невідомо."""

    name: str | None  # назва на трекері
    quality: str | None
    size: int | None  # байт
    tracker: str | None
    seeders: int | None  # на мить цього додавання
    audio_languages: list[str] | None


class HistoryBody(BaseModel):
    at: datetime
    who: str | None
    channel: str | None  # board, telegram; у старих записах — notificator
    method: Literal["stream", "download"]
    release: HistoryReleaseBody | None  # `null` — про роздачу нічого не відомо


class LastPlayedBody(BaseModel):
    at: datetime
    season: int | None  # серіал: сезон перегляду
    episode: int | None  # серіал: остання додивлена серія


class PlayVersionBody(BaseModel):
    hash: str
    name: str  # назва роздачі в журналі
    quality: str
    method: Literal["stream", "download"]
    replaced: bool  # тепер її на телевізорі нема


class PlayViewBody(BaseModel):
    at: datetime
    season: int | None  # серіал: сезон перегляду
    episode: int | None  # серіал: серія; `null` — фільм чи серія невідома


class PlayGroupBody(BaseModel):
    version: PlayVersionBody | None  # `null` — версія невідома
    views: list[PlayViewBody]  # найновіші першими


class NoteBody(BaseModel):
    text: str
    revision: int  # 0 — нотатку ще не писали


class NoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=MAX_NOTE)  # порожній — стерти
    revision: int = Field(ge=0)  # та, що людина бачила


class FoundRowBody(BaseModel):
    n: int  # номер роздачі: за ним її додають
    quality: str
    ua: bool
    size: int  # байт
    seeders: int | None


class FoundBody(BaseModel):
    """Знайдене з листа очікування: `id` запису листа, за ним дії «Стрімити», «Скачати», «Ще чекаємо»."""

    id: str
    rows: list[FoundRowBody]
    # Видача пошуку, як у `GET /board/searches/<id>`: групи за мовами, поради, найкраще для скачування. `null` — старша пропозиція.
    search: dict[str, Any] | None


class TitleWaitBody(BaseModel):
    id: str
    season: int | None
    state: Literal["waiting", "found"]
    stage: Literal["waiting", "adding", "better", "error"]


class TitleBody(BaseModel):
    id: str
    title: str
    year: int | None
    poster: str | None  # повна копія slate; `None` — нема
    available: bool
    downloading: int | None
    watched: bool
    wishlist: bool
    origin: Literal["slate", "outside", "watched", "found"]
    found: FoundBody | None
    unavailable: list[str]
    releases: list[ReleaseBody]
    history: list[HistoryBody]
    info_url: str  # сторінка твору в TMDB українською чи пошук за назвою
    tmdb_id: int | None  # id твору в TMDB; `null` — тайтл без твору чи каталог мовчав
    tmdb_exact: bool  # `info_url` веде саме на цей тайтл, а не на пошук за назвою
    waits: list[TitleWaitBody]  # записи автопошуку цього тайтла
    active_seasons: list[int]  # сезони з активною, не заміненою версією, за зростанням
    running: bool  # серіал ще виходить; завершений чи невідомо — `false`
    kind: Literal["movie", "tv"] | None  # тип; `null` — тайтл без твору
    overview: str | None  # український опис, а де його нема, англійський; `null` — нема
    genres: list[str] | None  # англійською, без перекладу; `null` — джерело не знає
    runtime_min: int | None  # фільм: хвилини; `null` — невідомо, для серіалу завжди
    seasons: (
        int | None
    )  # серіал: кількість сезонів; `null` — невідомо, для фільму завжди
    last_played: LastPlayedBody | None  # найновіший перегляд; `null` — не переглядали
    plays: list[
        PlayGroupBody
    ]  # перегляди за версіями, також заміненими; найновіші групи першими
    note: NoteBody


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
        if name not in {"video", "audio", "subtitles", "series", "download"}
    }
    return ReleaseBody(
        **fields,
        video=None if release.video is None else _video(release.video),
        audio=None if release.audio is None else [_audio(t) for t in release.audio],
        subtitles=None
        if release.subtitles is None
        else [_subtitle(t) for t in release.subtitles],
        series=None if release.series is None else SeriesBody(**asdict(release.series)),
        download=None if release.download is None else _download(release.download),
    )


def _download(download: DownloadState) -> DownloadBody:
    problem = download.problem
    return DownloadBody(
        percent=download.percent,
        speed=download.speed,
        eta=download.eta,
        remux=download.remux,
        problem=None
        if problem is None
        else ProblemBody(kind=problem.value, reason=problem.reason),
    )


def _history(item: HistoryItem) -> HistoryBody:
    release = item.release
    return HistoryBody(
        at=item.at,
        who=item.who,
        channel=item.channel,
        method=item.method,
        release=None if release is None else HistoryReleaseBody(**asdict(release)),
    )


def _note(note: TitleNote) -> NoteBody:
    return NoteBody(text=note.text, revision=note.revision)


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
        wishlist=item.wishlist,
        origin=card.origin,
        found=None
        if card.found is None
        else FoundBody(
            id=card.found.id,
            rows=[FoundRowBody(**asdict(r)) for r in card.found.rows],
            search=None
            if card.found.search is None
            else search_body(card.found.search),
        ),
        unavailable=card.unavailable,
        releases=[_release(r) for r in card.releases],
        history=[_history(h) for h in card.history],
        info_url=card.info_url,
        tmdb_id=card.tmdb_id,
        tmdb_exact=card.tmdb_exact,
        waits=[TitleWaitBody(**asdict(w)) for w in card.waits],
        active_seasons=card.active_seasons,
        running=card.running,
        kind=card.kind,
        overview=card.overview,
        genres=card.genres,
        runtime_min=card.runtime_min,
        seasons=card.seasons,
        last_played=None
        if card.last_played is None
        else LastPlayedBody(**asdict(card.last_played)),
        plays=[
            PlayGroupBody(
                version=None
                if group.version is None
                else PlayVersionBody(**asdict(group.version)),
                views=[PlayViewBody(**asdict(v)) for v in group.views],
            )
            for group in card.plays
        ],
        note=_note(card.note),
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
        found=item.found,
        wishlist=item.wishlist,
        unopened=item.unopened,
        new_episodes=item.new_episodes,
        problem=None
        if item.problem is None
        else ProblemBody(kind=item.problem.value, reason=item.problem.reason),
        kind=item.kind,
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
    notes: TitleNotes,
    follow: FollowSeries,
) -> None:
    router = APIRouter(tags=["board"])

    @router.get("/board/titles", response_model=WallBody)
    async def titles(  # noqa: PLR0913, PLR0917 — параметри запиту за контрактом API
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
        offset: Annotated[int, Query(ge=0)] = 0,
        q: Annotated[str, Query(max_length=MAX_QUERY)] = "",
        filter: WallFilter = "all",
        kind: WallKind | None = None,
        period: WallPeriod | None = None,
        availability: WallAvailability | None = None,
        quick: WallQuick | None = None,
        sort: WallSort | None = None,
        genre: Annotated[str | None, AfterValidator(_main_genre)] = None,
    ) -> WallBody:
        page = await wall.execute(
            offset=offset,
            limit=limit,
            query=q,
            view=filter,
            kind=kind,
            period=period,
            availability=availability,
            quick=quick,
            sort=sort,
            genre=genre,
        )
        return WallBody(
            items=[_body(item) for item in page.items],
            total=page.total,
            unavailable=page.unavailable,
        )

    @router.get("/board/genres", response_model=GenresBody)
    async def genres() -> GenresBody:
        return GenresBody(items=await wall.genres())

    @router.get("/board/titles/{title_id}", response_model=TitleBody)
    async def card(title_id: str) -> TitleBody:
        return _title(await title.execute(title_id))

    @router.post("/board/releases/{info_hash}/watch", status_code=204)
    async def start_watching(info_hash: str) -> Response:
        await follow.enable(info_hash)
        return Response(status_code=204)

    @router.post("/board/releases/{info_hash}/unwatch", status_code=204)
    async def stop_watching(info_hash: str) -> Response:
        await follow.disable(info_hash)
        return Response(status_code=204)

    @router.get("/board/titles/{title_id}/note", response_model=NoteBody)
    async def read_note(title_id: str) -> NoteBody:
        return _note(await notes.read(title_id))

    @router.put("/board/titles/{title_id}/note", response_model=NoteBody)
    async def save_note(title_id: str, body: NoteIn) -> NoteBody:
        return _note(await notes.save(title_id, body.text, body.revision))

    app.include_router(router)


def install_board_play(app: FastAPI, *, play: BuildPlay, jellyfin_port: int) -> None:
    router = APIRouter(tags=["board"])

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
