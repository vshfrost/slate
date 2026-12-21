"""Тексти скачування."""

from collections.abc import Mapping

from application.ports.messenger import Button, OutgoingMessage
from application.ports.torrents import DownloadTorrent
from application.search.replies import size_text
from domain.identity.access import Action
from domain.identity.ids import UserId

LIST_TITLE = "⬇️ Скачування"
READY_TITLE = "⬇️ готово в Jellyfin"
EMPTY = "Скачувань нема."
UNAVAILABLE = "❌ qBittorrent не відповідає"
FOREIGN = "❌ не додано: роздача вже є в qBittorrent поза slate"
UNKNOWN_SIZE = "❌ не додано: розмір роздачі невідомий, ліміт не перевірити"
GONE = "Цього скачування вже нема."
STALE = "Підтвердження застаріло, відкрий /downloads ще раз."
STALE_NOW = "Підтвердження застаріло, відкрий /now ще раз."
SHOWN = 15  # notificator: до 5 рядків по 3 кнопки
_PER_ROW = 3
_NAME = 120
_MINUTE = 60


def added(title: str) -> str:
    return f"⬇️ качаю: {title}\nПрогрес: /downloads"


def already(title: str) -> str:
    return f"✅ вже є в скачуваннях: {title}\nПрогрес: /downloads"


def failed(reason: str) -> str:
    return f"❌ не додано на скачування: {reason}"


def over_limit(limit: int, used: int, size: int) -> str:
    return (
        f"❌ не додано: вийде за ліміт {size_text(limit)}. Скачування займають "
        f"{size_text(used) if used else '0 ГБ'}, ця роздача — {size_text(size)}. "
        "Прибери зайве: /downloads"
    )


def no_space(free: int, needed: int) -> str:
    free_text = size_text(free) if free else "0 ГБ"
    return (
        f"❌ не додано: на диску нема місця. Вільно {free_text}, з тим, що вже "
        f"качається, треба {size_text(needed)}. Прибери зайве: /downloads"
    )


def ready(name: str, *, refreshed: bool, mention: UserId | None) -> OutgoingMessage:
    note = (
        ""
        if refreshed
        else "\nJellyfin не відповідає: зʼявиться після його наступного сканування"
    )
    return OutgoingMessage(title=READY_TITLE, text=name + note, mention=mention)


def _name(torrent: DownloadTorrent) -> str:
    name = torrent.name
    return name if len(name) <= _NAME else name[: _NAME - 1] + "…"


def _speed(speed: int) -> str:
    if speed <= 0:
        return "—"
    return f"{speed / 1024**2:.1f}".replace(".", ",") + " МБ/с"


def _eta(seconds: int | None) -> str:
    if seconds is None:
        return "—"
    if seconds < _MINUTE:
        return "<1 хв"
    hours, minutes = divmod(seconds // _MINUTE, 60)
    return f"{hours} год {minutes} хв" if hours else f"{minutes} хв"


def line(torrent: DownloadTorrent, from_start: int | None, step: str = "") -> str:
    """`step` — стан авторемуксу скачаного замість «готово»."""
    size = size_text(torrent.size)
    if torrent.progress >= 1:
        return f"{_name(torrent)} · {step or '✅ готово'} · {size}"
    parts = [_name(torrent), f"{int(torrent.progress * 100 + 1e-6)}%"]
    if from_start is not None:
        parts.append(f"готово з початку {from_start}%")
    parts += [_speed(torrent.speed), f"ETA {_eta(torrent.eta)}", size]
    return " · ".join(parts)


def listing(
    torrents: list[tuple[DownloadTorrent, int | None]],
    steps: Mapping[str, str] | None = None,
) -> OutgoingMessage:
    """(торент, «готово з початку»). Номер під списком відкриває дії."""
    if not torrents:
        return OutgoingMessage(title=LIST_TITLE, text=EMPTY)
    shown = torrents[:SHOWN]
    steps = steps or {}
    lines = [
        f"{n}. {line(t, start, steps.get(t.info_hash, ''))}"
        for n, (t, start) in enumerate(shown, 1)
    ]
    if len(torrents) > SHOWN:
        lines.append(f"… і ще {len(torrents) - SHOWN}")
    buttons = [
        Button(f"№{n}", Action.ITEM, {"h": t.info_hash})
        for n, (t, _) in enumerate(shown, 1)
    ]
    return OutgoingMessage(
        title=LIST_TITLE,
        text="\n".join(lines),
        buttons=tuple(
            tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
        ),
    )


def _origin(page: int | None) -> dict[str, str | int]:
    """Позначка «прийшли з `/now`, зі сторінки `page`» у даних кнопок."""
    return {} if page is None else {"p": page}


def item(torrent: DownloadTorrent, *, page: int | None = None) -> OutgoingMessage:
    choices = tuple(
        Button(
            label,
            Action.REMOVE,
            {"h": torrent.info_hash, "files": files, **_origin(page)},
        )
        for label, files in (("🧹 Видалити з файлами", 1), ("лише торент", 0))
    )
    return OutgoingMessage(
        title=LIST_TITLE,
        text=f"{_name(torrent)}\nЩо прибрати?",
        buttons=(choices,),
    )


def confirm(
    torrent: DownloadTorrent, *, files: int, until: int, page: int | None = None
) -> OutgoingMessage:
    question = (
        f"Видалити «{_name(torrent)}» разом із файлами?"
        if files
        else f"Прибрати лише торент «{_name(torrent)}»? Файли лишаться на диску."
    )
    args: dict[str, str | int] = {
        "h": torrent.info_hash,
        "files": files,
        "until": until,
        **_origin(page),
    }
    return OutgoingMessage(
        title=LIST_TITLE,
        text=question,
        buttons=(
            (
                Button("Так", Action.REMOVE_YES, args),
                Button(
                    "Ні",
                    Action.DOWNLOADS if page is None else Action.NOW,
                    _origin(page),
                ),
            ),
        ),
    )


def removed(name: str, *, files: int) -> str:
    if files:
        return f"🧹 видалено з файлами: {name}"
    return f"🧹 торент прибрано, файли лишились: {name}"


def message(text: str) -> OutgoingMessage:
    return OutgoingMessage(title=LIST_TITLE, text=text)
