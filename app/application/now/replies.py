"""Тексти `/now`."""

from dataclasses import dataclass

from application.ports.messenger import Button, OutgoingMessage
from domain.identity.access import Action

TITLE = "📺 Зараз"
EMPTY = "Зараз нічого нема."
NO_STREAMS = "⚠️ TorrServer не відповідає: стрімів не видно"
NO_DOWNLOADS = "⚠️ qBittorrent не відповідає: скачувань не видно"
GONE = "Цього стріму вже нема."
STALE = "Підтвердження застаріло, відкрий /now ще раз."
UNAVAILABLE = "❌ не прибрано: TorrServer не відповідає"
NOT_CONFIGURED = "❌ не прибрано: теку .strm не задано (SLATE_STRM_DIR)"
REMOVING = "⏳ прибираю зі стріму …"
# Ліміт клавіатури: до 5 рядків по 3 кнопки. Усе на 15 рядків — одна сторінка; більше —
# по 12, щоб лишився рядок гортання.
_ONE_PAGE = 15
_PAGE_SIZE = 12
_PER_ROW = 3
_NAME = 120


def _name(title: str) -> str:
    return title if len(title) <= _NAME else title[: _NAME - 1] + "…"


@dataclass(frozen=True, slots=True)
class Page:
    number: int
    count: int
    start: int  # індекси рядків сторінки: [start, stop)
    stop: int


def page_of(total: int, number: int) -> Page:
    """Номер поза списком (список скоротився) — найближча наявна сторінка."""
    size = _ONE_PAGE if total <= _ONE_PAGE else _PAGE_SIZE
    count = max(1, -(-total // size))
    number = min(max(number, 1), count)
    start = (number - 1) * size
    return Page(number, count, start, min(start + size, total))


def _rows(buttons: list[Button]) -> tuple[tuple[Button, ...], ...]:
    return tuple(
        tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
    )


def reload_buttons(page: int) -> tuple[tuple[Button, ...], ...]:
    return ((Button("🔄 Оновити", Action.NOW, {"p": page}),),)


def listing(
    streams: list[tuple[str, str]],
    downloads: list[tuple[str, str]],
    warnings: list[str],
    *,
    page: int,
) -> OutgoingMessage:
    """Стріми `(hash, назва)`, за ними скачування `(hash, рядок)`, одна нумерація; «🗑 N» — біля кожного."""
    total = len(streams) + len(downloads)
    view = page_of(total, page)
    rows = [
        (f"▶️ {_name(title)}", Action.DROP, info_hash) for info_hash, title in streams
    ]
    rows += [(f"⬇️ {line}", Action.ITEM, info_hash) for info_hash, line in downloads]
    lines: list[str] = []
    buttons: list[Button] = []
    for n, (text, action, info_hash) in enumerate(
        rows[view.start : view.stop], view.start + 1
    ):
        lines.append(f"{n}. {text}")
        buttons.append(Button(f"🗑 {n}", action, {"h": info_hash, "p": view.number}))
    if total > view.stop:
        lines.append(f"… і ще {total - view.stop}")
    if not lines and not warnings:
        lines = [EMPTY]
    turn = [
        Button(label, Action.NOW, {"p": number})
        for label, number in (("◀️", view.number - 1), ("▶️", view.number + 1))
        if 1 <= number <= view.count
    ]
    keyboard = _rows(buttons) + ((tuple(turn),) if turn else ())
    return OutgoingMessage(
        title=TITLE, text="\n".join(lines + warnings), buttons=keyboard, local=True
    )


def confirm(info_hash: str, title: str, *, until: int, page: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text=f"Прибрати зі стріму «{_name(title)}»? Торент і його .strm зникнуть.",
        buttons=(
            (
                Button("Так", Action.DROP_YES, {"h": info_hash, "until": until}),
                Button("Ні", Action.NOW, {"p": page}),
            ),
        ),
        local=True,
    )


def removed(title: str, *, refreshed: bool, torrent_left: bool) -> str:
    if torrent_left:
        text = (
            f"⚠️ .strm прибрано, але торент не вдалося прибрати з TorrServer: "
            f"{_name(title)}\nПовтори з /now"
        )
    else:
        text = f"🗑 прибрано зі стріму: {_name(title)}"
    if not refreshed:
        text += "\nJellyfin не відповідає: картка зникне пізніше"
    return text


def failed(reason: str) -> str:
    return f"❌ не прибрано: {reason}"


def message(text: str) -> OutgoingMessage:
    return OutgoingMessage(title=TITLE, text=text)
