"""Пошук для борди: ті самі групи, відбір і поради, що в чаті, з відзнаками й швидкістю. Чисті функції.

Роздачі, що не потрапили в жодну групу, у відповіді немає; лише «найкраще для скачування» може бути поза групами.
Рядок про місце в групі — той самий, що в чаті; залишок місця береться з запису пошуку (`space_left`).

Лінка на завантаження й hash у відповідь не йдуть; назва трекера й безпечна адреса сторінки роздачі — йдуть.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from application.ports.searches import SEARCH_TTL, SearchRecord, SearchRow
from application.search import replies, version_list
from application.search.owned import Owned
from application.search.recommendation import Advice, Recommendation, recommend
from domain.identity.access import Action
from domain.releases.file_facts import FileFacts
from domain.search.language_state import track_languages
from domain.series.episode_count import from_name
from domain.settings.values import short_language

type Status = Literal["searching", "checking", "ready", "failed", "expired"]

STABLE_STREAM = "Найстабільніший стрім"
PAUSES = "Можливі паузи: запас швидкості невеликий"
EXPIRED = "Пошук застарів, повтори."
ON_TV = "Уже на телевізорі"
_STREAM_ADVICE = "🟢 стрім"  # швидкість удвічі більша за потрібну: поріг порадника
_BUFFER_ADVICE = "🟡"  # від 1,3 до 2
_PENDING = "перевіряється…"
_UNCHECKED = "не вдалося перевірити"


@dataclass(frozen=True, slots=True)
class VideoView:
    codec: str | None
    width: int | None
    height: int | None
    hdr: str | None


@dataclass(frozen=True, slots=True)
class AudioView:
    language: str | None
    title: str | None
    channels: int | None
    state: Literal["confirmed", "likely", "unknown"]


@dataclass(frozen=True, slots=True)
class SubtitleView:
    language: str | None
    format: str | None


@dataclass(frozen=True, slots=True)
class FactsView:
    """Що відомо про прочитаний файл; `None` — невідомо, а не порожньо."""

    video: VideoView | None
    audio: tuple[AudioView, ...]
    subtitles: tuple[SubtitleView, ...]


@dataclass(frozen=True, slots=True)
class EpisodesView:
    have: int
    total: int | None
    source: Literal["files", "name"]


@dataclass(frozen=True, slots=True)
class RowView:
    n: int  # місце роздачі в пошуку (з 1): за ним додають
    mark: (
        Literal["stream", "download"] | None
    )  # ▶️ чи ⬇️ у групі; `None` — «найкраще для скачування» поза групами
    quality: str
    source: str
    badge: str | None
    best_download: bool
    action: Literal["stream", "download"]
    reason: str
    warning: str | None
    have_mbps: float | None
    need_mbps: float | None
    size: int
    added: str | None
    title: str | None  # назва роздачі — лише коли не певні, що це той твір
    checked: bool
    ua: bool
    facts: FactsView | None = None
    episodes: EpisodesView | None = None
    languages: tuple[str, ...] = ()  # встановлені мови: спершу зі списку налаштувань
    language_state: Literal["confirmed", "likely", "unknown"] | None = (
        None  # `None` — файл ще не перевірено
    )
    tracker: str = ""  # назва трекера
    page_url: str | None = None  # сторінка роздачі на трекері; `None` — адреси нема
    speed_source: Literal["measured", "estimated"] | None = (
        None  # звідки `have_mbps`; `None` — швидкість невідома
    )
    measured_at: str | None = None  # коли виміряно (ISO 8601); `None` — не виміряно
    long_check: Literal["idle", "running", "done", "failed"] = "idle"


@dataclass(frozen=True, slots=True)
class HiddenView:
    """Скільки версій сховано з видачі й чому."""

    no_language: int
    few_seeders: int


@dataclass(frozen=True, slots=True)
class GroupView:
    heading: str
    rows: tuple[RowView, ...]
    space_line: str | None  # краща роздача мови не влазить: «Є 4K …, бракує місця: …»


@dataclass(frozen=True, slots=True)
class SearchView:
    id: str
    query: str
    title: str
    year: int | None
    poster: str | None
    chosen: bool  # твір вибрала людина; інакше пошук за текстом, і нижчі поля порожні
    tmdb_id: int | None
    kind: Literal["movie", "tv"] | None
    season: (
        int | None
    )  # сезон вибраного серіалу; None — фільм, текст чи воркер ще не визначив
    space_left: (
        int | None
    )  # скільки байтів ще вміщається в ліміт скачувань; None — не рахували
    status: Status
    checked: int
    total: int
    message: str | None
    notes: tuple[str, ...]
    on_tv: bool
    groups: tuple[GroupView, ...]
    best_download: RowView | None
    hidden: HiddenView
    versions: tuple[
        RowView, ...
    ] = ()  # усі придатні версії одним списком, найкращі першими
    recommendation: Recommendation | None = (
        None  # одна версія й спосіб; `None` — `message` каже чому
    )


def status_of(record: SearchRecord, now: datetime) -> Status:
    if now - record.created_at >= SEARCH_TTL:
        return "expired"
    if record.failure:
        return "failed"
    if record.pending:
        return "searching"
    if any(not row.check for row in record.rows):
        return "checking"
    return "ready"


def advised(row: SearchRow) -> Action | None:
    """Що радить рядок; `None` — спершу питання."""
    return replies.recommended(row)


def needs_question(action: Action, row: SearchRow) -> bool:
    """Скачати можна те, що радять стрімити; решта проти поради — лише після підтвердження."""
    advice = advised(row)
    return not (
        advice is action or (action is Action.DOWNLOAD and advice is Action.STREAM)
    )


def reason(row: SearchRow) -> str:
    """Причина поради без значка: «стрім», «скачати ~5 год», «не вдалося перевірити»."""
    if not row.check:
        return _PENDING
    if not replies.is_checked(row):
        return _UNCHECKED
    text = row.advice.split(" ", 1)[1] if " " in row.advice else row.advice
    return " · ".join((text, *replies.not_playable(row)))


_MARKS = {replies.STREAM_MARK: Action.STREAM, replies.DOWNLOAD_MARK: Action.DOWNLOAD}


def _name(action: Action) -> Literal["stream", "download"]:
    return "stream" if action is Action.STREAM else "download"


def facts_of(file: FileFacts | None, title: str = "") -> FactsView | None:
    """Те, що прочитано з файлу; `None` — файл не читали. `title` — назва роздачі для мов непідписаних доріжок."""
    if file is None:
        return None
    states = track_languages(file.audio, title)
    video = file.video
    return FactsView(
        video=None
        if video is None
        else VideoView(video.codec, video.width, video.height, video.hdr),
        audio=tuple(
            AudioView(a.language, a.title, a.channels, found.state)
            for a, found in zip(file.audio, states, strict=True)
        ),
        subtitles=tuple(SubtitleView(s.language, s.format) for s in file.subtitles),
    )


def episodes_of(row: SearchRow, *, movie: bool) -> EpisodesView | None:
    """Серії за файлами роздачі, а коли файли не читали — за назвою; фільм серій не має."""
    if movie:
        return None
    counted = row.episodes or from_name(row.title)
    if counted is None:
        return None
    return EpisodesView(counted.have, counted.total, counted.source)


def _row(  # noqa: PLR0913 — номер, мітка групи, найкраще, власник і тип твору окремо
    row: SearchRow,
    n: int,
    mark: Action | None,
    *,
    best: bool,
    owned: Owned,
    movie: bool,
) -> RowView:
    """`mark` — ▶️ чи ⬇️ групи за мовою; `None` — «найкраще для скачування» поза групами: дія «Скачати»."""
    label = owned.label(row.info_hash) if row.info_hash else ""
    return RowView(
        n=n,
        mark=None if mark is None else _name(mark),
        quality=replies.screen_text(row),
        source=replies.SOURCE.get(row.source, ""),
        badge=STABLE_STREAM if _stable(row) else None,
        best_download=best,
        action=_name(mark or Action.DOWNLOAD),
        reason=reason(row),
        warning=PAUSES if row.advice.startswith(_BUFFER_ADVICE) else None,
        have_mbps=row.speed_mbps,
        need_mbps=row.bitrate_mbps,
        size=row.size,
        added=label or None,
        title=row.title if row.doubt else None,
        checked=replies.is_checked(row),
        ua=row.ua,
        facts=facts_of(row.file, row.title),
        episodes=episodes_of(row, movie=movie),
        languages=tuple(short_language(code) or code for code in row.langs.split()),
        language_state=_state_of(row),
        tracker=row.indexer,
        page_url=row.page_url or None,
        speed_source=_speed_source(row),
        measured_at=row.measured_at or None,
        long_check=_long_check(row),
    )


def _speed_source(row: SearchRow) -> Literal["measured", "estimated"] | None:
    if row.speed_source == "measured":
        return "measured"
    return "estimated" if row.speed_source == "estimated" else None


def _long_check(row: SearchRow) -> Literal["idle", "running", "done", "failed"]:
    if row.long_check == "running":
        return "running"
    if row.long_check == "done":
        return "done"
    return "failed" if row.long_check == "failed" else "idle"


def _state_of(row: SearchRow) -> Literal["confirmed", "likely", "unknown"] | None:
    if row.language_state == "confirmed":
        return "confirmed"
    if row.language_state == "likely":
        return "likely"
    return "unknown" if row.language_state == "unknown" else None


def _stable(row: SearchRow) -> bool:
    """Швидкість удвічі більша за потрібну, а файл не «гальмує» чи «інша роздача»."""
    return row.advice == _STREAM_ADVICE and not replies.not_playable(row)


def view_of(
    record: SearchRecord, *, status: Status, owned: Owned, on_tv: bool
) -> SearchView:
    """Усе, що показує вікно пошуку; після закінчення строку — лише текст."""
    rows = () if status == "expired" else record.rows
    shown = replace(record, rows=rows)
    layout = replies.build_layout(shown)
    best = replies.best_download_index(shown)
    movie = record.chosen and record.match is not None and record.match.kind == "movie"

    def listed(index: int) -> RowView:
        row = rows[index]
        mark = Action.STREAM if replies.usable(shown, row)[0] else Action.DOWNLOAD
        return _row(row, index + 1, mark, best=index == best, owned=owned, movie=movie)

    def one(entry: replies.Entry) -> RowView:
        return _row(
            rows[entry.index],
            entry.index + 1,
            _MARKS[entry.mark],
            best=entry.index == best,
            owned=owned,
            movie=movie,
        )

    advice = recommend(shown, owned) if status == "ready" else Advice(None, None)
    return SearchView(
        id=record.id.hex,
        query=record.query,
        title=record.title or record.query,
        year=record.year,
        poster=None if record.match is None else record.match.poster,
        chosen=record.chosen and record.match is not None,
        tmdb_id=record.match.tmdb_id if record.chosen and record.match else None,
        kind=record.match.kind if record.chosen and record.match else None,
        season=record.season if record.chosen else None,
        space_left=None if status == "expired" else record.space_left,
        status=status,
        checked=sum(bool(row.check) for row in rows),
        total=len(rows),
        message=_message(
            record,
            status,
            has_view=bool(layout.buttons) or any(i is not None for i in layout.tight),
            advice=advice,
        ),
        notes=() if status == "expired" else record.notes,
        on_tv=on_tv and status != "expired",
        groups=tuple(
            GroupView(
                heading,
                tuple(one(entry) for entry in entries),
                None if tight is None else replies.space_line(shown, rows[tight]),
            )
            for (heading, entries), tight in zip(
                layout.groups, layout.tight, strict=True
            )
            if entries or tight is not None
        ),
        best_download=(
            None
            if best is None
            else _row(rows[best], best + 1, None, best=True, owned=owned, movie=movie)
        ),
        hidden=HiddenView(
            no_language=sum(row.hidden == "no_language" for row in rows),
            few_seeders=sum(row.hidden == "few_seeders" for row in rows),
        ),
        versions=tuple(listed(index) for index in version_list.suited(shown)),
        recommendation=advice.recommendation,
    )


def _message(
    record: SearchRecord, status: Status, *, has_view: bool, advice: Advice
) -> str | None:
    if status == "expired":
        return EXPIRED
    if status == "failed":
        return record.failure
    if status == "ready":
        if advice.message:
            return advice.message
        if not has_view:
            return replies.nothing_shown(record)
    return None
