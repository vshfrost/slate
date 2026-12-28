"""Тексти скачування."""

from application.ports.messenger import Button, NoticeKind, OutgoingMessage
from application.ports.torrents import DownloadTorrent
from application.search.replies import left_text, size_text
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.releases.download_problem import Problem

LIST_TITLE = "⬇️ Скачування"
READY_TITLE = "⬇️ готово в Jellyfin"
STOPPED_TITLE = "❌ скачування зупинилось"
UNAVAILABLE = "❌ qBittorrent не відповідає"
FOREIGN = "❌ не додано: роздача вже є в qBittorrent поза slate"
UNKNOWN_SIZE = "❌ не додано: розмір роздачі невідомий, ліміт не перевірити"
GONE = "Цього скачування вже нема."
REMOVING = "🧹 видаляю…"
STALE = "Підтвердження застаріло, відкрий /now ще раз."
OLD_LIST = "Цей список застарів, відкрий /now."
_NAME = 120
_MINUTE = 60


def added(title: str) -> str:
    return f"⬇️ качаю: {title}\nПрогрес: /now"


def already(title: str) -> str:
    return f"✅ вже є в скачуваннях: {title}\nПрогрес: /now"


def failed(reason: str) -> str:
    return f"❌ не додано на скачування: {reason}"


def over_limit(limit: int, left: int, size: int) -> str:
    return (
        f"❌ не додано: вийде за ліміт {size_text(limit)}. "
        f"Лишилося {left_text(left)}, треба {size_text(size)}. Прибери зайве: /now"
    )


def no_space(left: int, size: int) -> str:
    return (
        "❌ не додано: на диску нема місця з тим, що вже качається. "
        f"Лишилося {left_text(left)}, треба {size_text(size)}. Прибери зайве: /now"
    )


def ready(name: str, *, refreshed: bool, mention: UserId | None) -> OutgoingMessage:
    note = (
        ""
        if refreshed
        else "\nJellyfin не відповідає: зʼявиться після його наступного сканування"
    )
    return OutgoingMessage(
        title=READY_TITLE,
        text=name + note,
        mention=mention,
        notice=NoticeKind.DOWNLOADED,
    )


def stopped(name: str, problem: Problem, *, mention: UserId | None) -> OutgoingMessage:
    """Скачування зупинилось: помилка qBittorrent, зниклі файли чи нема даних."""
    return OutgoingMessage(
        title=STOPPED_TITLE,
        text=f"{name}\n{problem.reason}",
        mention=mention,
        notice=NoticeKind.DOWNLOAD_FAILED,
    )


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
    problem = torrent.problem
    if torrent.progress >= 1:
        done = f"❌ {problem.reason}" if problem else step or "✅ готово"
        return f"{_name(torrent)} · {done} · {size}"
    parts = [_name(torrent), f"{int(torrent.progress * 100 + 1e-6)}%"]
    if problem:
        parts.append(f"❌ {problem.reason}")
    if from_start is not None:
        parts.append(f"готово з початку {from_start}%")
    parts += [_speed(torrent.speed), f"ETA {_eta(torrent.eta)}", size]
    return " · ".join(parts)


def item(torrent: DownloadTorrent, *, page: int) -> OutgoingMessage:
    choices = tuple(
        Button(
            label,
            Action.REMOVE,
            {"h": torrent.info_hash, "files": files, "p": page},
        )
        for label, files in (("🧹 Видалити з файлами", 1), ("лише торент", 0))
    )
    return OutgoingMessage(
        title=LIST_TITLE,
        text=f"{_name(torrent)}\nЩо прибрати?",
        buttons=(choices,),
        local=True,
    )


REPLACEABLE = "Тайтл чекає в листі очікування з автододаванням. Файл може бути замінений кращою версією."


def confirm(
    torrent: DownloadTorrent,
    *,
    files: int,
    until: int,
    page: int,
    replaceable: bool = False,
) -> OutgoingMessage:
    question = (
        f"Видалити «{_name(torrent)}» разом із файлами?"
        if files
        else f"Прибрати лише торент «{_name(torrent)}»? Файли лишаться на диску."
    )
    if replaceable and not files:
        question += "\n" + REPLACEABLE
    args: dict[str, str | int] = {
        "h": torrent.info_hash,
        "files": files,
        "until": until,
        "p": page,
    }
    return OutgoingMessage(
        title=LIST_TITLE,
        text=question,
        buttons=(
            (
                Button("Так", Action.REMOVE_YES, args),
                Button("Ні", Action.NOW, {"p": page}),
            ),
        ),
        local=True,
    )


def removed(name: str, *, files: int, refreshed: bool = True) -> str:
    if files:
        note = "" if refreshed else "\nJellyfin не відповідає: картка зникне пізніше"
        return f"🧹 видалено з файлами: {name}{note}"
    return f"🧹 торент прибрано, файли лишились: {name}"


def message(text: str) -> OutgoingMessage:
    return OutgoingMessage(title=LIST_TITLE, text=text)
