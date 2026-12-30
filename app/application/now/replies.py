"""Тексти й вигляд `/now`: список з двома таблицями, картки стріму й скачування, питання про прибирання."""

from dataclasses import dataclass

from application.now import view
from application.now.names import Title, parse, together
from application.ports.messenger import BlockKind, Button, CardBlock, OutgoingMessage
from application.ports.torrents import DownloadTorrent
from application.search.replies import size_text
from domain.identity.access import Action
from domain.releases.download_problem import TorrentState

TITLE = view.TITLE
AVAILABLE = "Доступно до перегляду"
LOADING = "Завантажується"
EMPTY = "Зараз нічого нема."
NO_STREAMS = "⚠️ TorrServer не відповідає: стрімів не видно"
NO_DOWNLOADS = "⚠️ qBittorrent не відповідає: скачувань не видно"
GONE = "Цього стріму вже нема."
STALE = "Підтвердження застаріло, відкрий /now ще раз."
UNAVAILABLE = "❌ не прибрано: TorrServer не відповідає"
NOT_CONFIGURED = "❌ не прибрано: теку .strm не задано (SLATE_STRM_DIR)"
REMOVING = "⏳ прибираю зі стріму …"
# Усе на 15 тайтлів — одна сторінка; більше — по 12, щоб лишився ряд гортання.
_ONE_PAGE = 15
_PAGE_SIZE = 12
_MINUTE = 60
_WAITING = {
    TorrentState.PAUSED: "пауза",
    TorrentState.QUEUED: "черга",
    TorrentState.CHECKING: "перевірка файлів",
}


@dataclass(frozen=True, slots=True)
class Page:
    number: int
    count: int
    start: int  # індекси тайтлів сторінки: [start, stop)
    stop: int


def page_of(total: int, number: int) -> Page:
    """Номер поза списком (список скоротився) — найближча наявна сторінка."""
    size = _ONE_PAGE if total <= _ONE_PAGE else _PAGE_SIZE
    count = max(1, -(-total // size))
    number = min(max(number, 1), count)
    start = (number - 1) * size
    return Page(number, count, start, min(start + size, total))


@dataclass(frozen=True, slots=True)
class DownloadRow:
    torrent: DownloadTorrent
    step: str = ""  # стан авторемуксу скачаного замість «Скачано»


def _speed(speed: int) -> str:
    return f"{speed / 1024**2:.1f}".replace(".", ",") + " МБ/с"


def _eta(seconds: int) -> str:
    if seconds < _MINUTE:
        return "<1 хв"
    hours, minutes = divmod(seconds // _MINUTE, 60)
    return f"{hours} год {minutes} хв" if hours else f"{minutes} хв"


def _percent(torrent: DownloadTorrent) -> str:
    return f"{int(torrent.progress * 100 + 1e-6)}%"


def _progress(torrent: DownloadTorrent) -> str:
    """«45% · 5,0 МБ/с · ще 10 хв»; пауза, черга й перевірка файлів — без швидкості й часу."""
    parts = [_percent(torrent)]
    if torrent.problem:
        parts.append(f"❌ {torrent.problem.reason}")
    elif torrent.state in _WAITING:
        parts.append(_WAITING[torrent.state])
    else:
        if torrent.speed > 0:
            parts.append(_speed(torrent.speed))
        if torrent.eta is not None:
            parts.append(f"ще {_eta(torrent.eta)}")
    return " · ".join(parts)


def _done_status(row: DownloadRow) -> str:
    problem = row.torrent.problem
    return f"❌ {problem.reason}" if problem else row.step or "Скачано"


def _stream_note(title: Title) -> str:
    return together(" · ".join(("Стрім", *title.details)))


def _download_note(row: DownloadRow, title: Title) -> str:
    torrent = row.torrent
    if torrent.progress < 1:
        return together(_progress(torrent))
    parts = (_done_status(row), *title.details, size_text(torrent.size))
    return together(" · ".join(parts))


def _cell(label: str, action: Action, data: dict[str, str | int], note: str) -> Button:
    return Button(label, action, data, link=True, note=note)


def listing(
    streams: list[tuple[str, str]],
    downloads: list[DownloadRow],
    warnings: list[str],
    *,
    page: int,
) -> OutgoingMessage:
    """Стріми `(hash, назва)`, за ними скачане й недокачане: «Доступно до перегляду» і «Завантажується»."""
    total = len(streams) + len(downloads)
    shown = page_of(total, page)
    ready: list[tuple[bool, Button]] = []
    for info_hash, raw in streams:
        title = parse(raw)
        data = view.args(h=info_hash, p=shown.number)
        cell = _cell(f"▶️ {title.short}", Action.STREAM_CARD, data, _stream_note(title))
        ready.append((True, cell))
    for row in downloads:
        torrent = row.torrent
        title = parse(torrent.name)
        done = torrent.progress >= 1
        mark = "💾" if done else "⬇️"
        cell = _cell(
            f"{mark} {title.short}",
            Action.ITEM,
            view.args(h=torrent.info_hash, p=shown.number),
            _download_note(row, title),
        )
        ready.append((done, cell))
    on_page = ready[shown.start : shown.stop]
    blocks: list[CardBlock] = []
    for heading, wanted in ((AVAILABLE, True), (LOADING, False)):
        cells = tuple(cell for done, cell in on_page if done is wanted)
        if cells:
            blocks += [
                view.paragraph(heading),
                CardBlock(BlockKind.TABLE, buttons=cells),
            ]
    blocks += [view.paragraph(warning) for warning in warnings]
    if not blocks:
        blocks = [view.paragraph(EMPTY)]
    turn = tuple(
        Button(label, Action.NOW, view.args(p=number))
        for label, number in (("◀️", shown.number - 1), ("▶️", shown.number + 1))
        if 1 <= number <= shown.count
    )
    if turn:
        blocks.append(view.row(*turn))
    return view.rich(TITLE, tuple(blocks))


def _lines(*texts: str) -> list[CardBlock]:
    return [view.paragraph(text) for text in texts if text]


def stream_card(info_hash: str, raw: str, *, page: int) -> OutgoingMessage:
    title = parse(raw)
    status = " · ".join(("На стрімі", *title.details))
    drop = Button("🗑 Прибрати", Action.DROP, view.args(h=info_hash, p=page))
    blocks = [
        *_lines(title.other, together(status)),
        view.row(drop),
        view.row(view.back_button(page)),
    ]
    return view.rich(f"▶️ {title.full}", tuple(blocks))


def download_card(
    torrent: DownloadTorrent, from_start: int | None, *, page: int, step: str = ""
) -> OutgoingMessage:
    title = parse(torrent.name)
    size = size_text(torrent.size)
    base = view.args(h=torrent.info_hash, p=page)
    if torrent.progress >= 1:
        status = " · ".join(
            (_done_status(DownloadRow(torrent, step)), *title.details, size)
        )
        kind = "серіал" if title.season else "фільм"
        buttons = (
            Button("🗑 З файлами", Action.REMOVE, {**base, "files": 1}),
            Button("🗑 Лише торент", Action.REMOVE, {**base, "files": 0}),
        )
        blocks = [
            *_lines(title.other, together(status)),
            view.row(*buttons),
            *_lines(f"«Лише торент»: {kind} лишиться на диску й у Jellyfin"),
        ]
        mark = "💾"
    else:
        start = f"Готово з початку {from_start}%" if from_start is not None else ""
        drop = Button("🗑 Прибрати", Action.REMOVE, {**base, "files": 1, "part": 1})
        blocks = [
            *_lines(
                title.other,
                together(" · ".join((*title.details, size))),
                together(_progress(torrent)),
                start,
            ),
            view.row(drop),
        ]
        mark = "⬇️"
    blocks.append(view.row(view.back_button(page)))
    return view.rich(f"{mark} {title.full}", tuple(blocks))


def confirm(info_hash: str, raw: str, *, until: int, page: int) -> OutgoingMessage:
    return view.rich(
        TITLE,
        (
            view.paragraph(
                f"Прибрати зі стріму «{raw}»? Торент і його .strm зникнуть."
            ),
            view.row(
                Button("Так", Action.DROP_YES, view.args(h=info_hash, until=until)),
                Button("Ні", Action.NOW, view.args(p=page)),
            ),
        ),
    )


def message(text: str) -> OutgoingMessage:
    return view.message(text)


def removed(title: str, *, refreshed: bool, torrent_left: bool) -> str:
    if torrent_left:
        text = (
            f"⚠️ .strm прибрано, але торент не вдалося прибрати з TorrServer: "
            f"{title}\nПовтори з /now"
        )
    else:
        text = f"🗑 прибрано зі стріму: {title}"
    if not refreshed:
        text += "\nJellyfin не відповідає: картка зникне пізніше"
    return text


def failed(reason: str) -> str:
    return f"❌ не прибрано: {reason}"
