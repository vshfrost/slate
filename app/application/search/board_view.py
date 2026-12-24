"""Пошук для борди: ті самі групи, відбір і поради, що в чаті, з відзнаками й швидкістю. Чисті функції.

Роздачі, що не потрапили в жодну групу, у відповіді немає; лише «найкраще для скачування» може бути поза групами.

Лінка роздачі, трекера й hash у відповідь не йдуть.
"""

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Literal

from application.ports.searches import SEARCH_TTL, SearchRecord, SearchRow
from application.search import replies
from application.search.owned import Owned
from domain.identity.access import Action
from domain.releases.quality_sort import is_quality
from domain.settings.values import DEFAULT_MIN_QUALITY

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


@dataclass(frozen=True, slots=True)
class GroupView:
    heading: str
    rows: tuple[RowView, ...]


@dataclass(frozen=True, slots=True)
class SearchView:
    id: str
    query: str
    title: str
    year: int | None
    poster: str | None
    status: Status
    checked: int
    total: int
    message: str | None
    notes: tuple[str, ...]
    on_tv: bool
    groups: tuple[GroupView, ...]
    best_download: RowView | None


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


def best_download_index(
    rows: tuple[SearchRow, ...], min_quality: str = DEFAULT_MIN_QUALITY
) -> int | None:
    """Найякісніша роздача з порадою «скачати», що влізе на диск, серед усіх мов; найкращі першими."""
    best: int | None = None
    for index, row in enumerate(rows):
        if row.unwanted or not (
            "скачати" in row.advice
            and is_quality(row, min_quality)
            and replies.is_checked(row)
            and replies.can_download(row)
        ):
            continue
        if best is None or replies.quality_rank(row) > replies.quality_rank(rows[best]):
            best = index
    return best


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


def _row(
    row: SearchRow, n: int, mark: Action | None, *, best: bool, owned: Owned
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
    )


def _stable(row: SearchRow) -> bool:
    """Швидкість удвічі більша за потрібну, а файл не «гальмує» чи «інша роздача»."""
    return row.advice == _STREAM_ADVICE and not replies.not_playable(row)


def view_of(
    record: SearchRecord, *, status: Status, owned: Owned, on_tv: bool
) -> SearchView:
    """Усе, що показує вікно пошуку; після закінчення строку — лише текст."""
    rows = () if status == "expired" else record.rows
    shown = replace(record, rows=rows)
    best = best_download_index(rows, record.min_quality)
    layout = replies.build_layout(shown)

    def one(entry: replies.Entry) -> RowView:
        return _row(
            rows[entry.index],
            entry.index + 1,
            _MARKS[entry.mark],
            best=entry.index == best,
            owned=owned,
        )

    return SearchView(
        id=record.id.hex,
        query=record.query,
        title=record.title or record.query,
        year=record.year,
        poster=None if record.match is None else record.match.poster,
        status=status,
        checked=sum(bool(row.check) for row in rows),
        total=len(rows),
        message=_message(
            record, status, has_view=bool(layout.picks) or best is not None
        ),
        notes=() if status == "expired" else record.notes,
        on_tv=on_tv and status != "expired",
        groups=tuple(
            GroupView(heading, tuple(one(entry) for entry in entries))
            for heading, entries in layout.groups
            if entries
        ),
        best_download=(
            None
            if best is None
            else _row(rows[best], best + 1, None, best=True, owned=owned)
        ),
    )


def _message(record: SearchRecord, status: Status, *, has_view: bool) -> str | None:
    if status == "expired":
        return EXPIRED
    if status == "failed":
        return record.failure
    if status == "ready" and not has_view:
        return replies.nothing_shown(record)
    return None
