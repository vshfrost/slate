"""Тексти `/now`."""

from application.download import replies as download_replies
from application.ports.messenger import Button, OutgoingMessage
from application.ports.torrents import DownloadTorrent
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
# notificator: до 5 рядків по 3 кнопки, тож «🗑» вистачає на 15 стрімів.
STREAMS_SHOWN = 15
DOWNLOADS_SHOWN = 10
_PER_ROW = 3
_NAME = 120


def _name(title: str) -> str:
    return title if len(title) <= _NAME else title[: _NAME - 1] + "…"


def listing(
    streams: list[tuple[str, str]],
    downloads: list[DownloadTorrent],
    warnings: list[str],
) -> OutgoingMessage:
    """Стріми `(hash, назва)`, за ними скачування, одна нумерація; «🗑» — лише у стрімів."""
    shown = streams[:STREAMS_SHOWN]
    lines = [f"▶️ {_name(title)}" for _, title in shown]
    lines += [
        f"⬇️ {download_replies.line(t, None)}" for t in downloads[:DOWNLOADS_SHOWN]
    ]
    lines = [f"{n}. {text}" for n, text in enumerate(lines, 1)]
    hidden = len(streams) - len(shown) + max(0, len(downloads) - DOWNLOADS_SHOWN)
    if hidden:
        lines.append(f"… і ще {hidden}")
    if not lines and not warnings:
        lines = [EMPTY]
    buttons = [
        Button(f"🗑 {n}", Action.DROP, {"h": info_hash})
        for n, (info_hash, _) in enumerate(shown, 1)
    ]
    return OutgoingMessage(
        title=TITLE,
        text="\n".join(lines + warnings),
        buttons=tuple(
            tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
        ),
    )


def confirm(info_hash: str, title: str, *, until: int) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text=f"Прибрати зі стріму «{_name(title)}»? Торент і його .strm зникнуть.",
        buttons=(
            (
                Button("Так", Action.DROP_YES, {"h": info_hash, "until": until}),
                Button("Ні", Action.NOW),
            ),
        ),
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
        text += "\nJellyfin не відповідає: зникне після його наступного сканування"
    return text


def failed(reason: str) -> str:
    return f"❌ не прибрано: {reason}"


def message(text: str) -> OutgoingMessage:
    return OutgoingMessage(title=TITLE, text=text)
