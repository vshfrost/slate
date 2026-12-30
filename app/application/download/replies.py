"""Тексти скачування."""

from dataclasses import dataclass

from application.now import view
from application.ports.messenger import Button, NoticeKind, OutgoingMessage
from application.ports.torrents import DownloadTorrent
from application.search.replies import left_text, size_text
from domain.identity.access import Action
from domain.identity.ids import UserId
from domain.releases.download_problem import Problem

READY_TITLE = "⬇️ готово в Jellyfin"
STOPPED_TITLE = "❌ скачування зупинилось"
UNAVAILABLE = "❌ qBittorrent не відповідає"
FOREIGN = "❌ не додано: роздача вже є в qBittorrent поза slate"
UNKNOWN_SIZE = "❌ не додано: розмір роздачі невідомий, ліміт не перевірити"
GONE = "Цього скачування вже нема."
REMOVING = "🧹 видаляю…"
STALE = "Підтвердження застаріло, відкрий /now ще раз."
OLD_LIST = "Цей список застарів, відкрий /now."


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


REPLACEABLE = "Тайтл чекає в листі очікування з автододаванням. Файл може бути замінений кращою версією."


@dataclass(frozen=True, slots=True)
class Removal:
    """Що прибираємо: з файлами чи лише торент, недокачане (`part`), чи може файл замінити краща версія."""

    files: int
    part: bool = False
    replaceable: bool = False


def confirm(
    torrent: DownloadTorrent, removal: Removal, *, until: int, page: int
) -> OutgoingMessage:
    name = torrent.name
    if removal.part:
        question = f"Прибрати «{name}»? Недокачаний файл теж зникне."
    elif removal.files:
        question = f"Видалити «{name}» разом із файлами?"
    else:
        question = f"Прибрати лише торент «{name}»? Файли лишаться на диску."
    if removal.replaceable and not removal.files:
        question += "\n" + REPLACEABLE
    args: dict[str, str | int] = view.args(
        h=torrent.info_hash, files=removal.files, until=until, p=page
    )
    if removal.part:
        args["part"] = 1
    return view.rich(
        view.TITLE,
        (
            view.paragraph(question),
            view.row(
                Button("Так", Action.REMOVE_YES, args),
                Button("Ні", Action.NOW, view.args(p=page)),
            ),
        ),
    )


def removed(name: str, *, files: int, refreshed: bool = True) -> str:
    if files:
        note = "" if refreshed else "\nJellyfin не відповідає: картка зникне пізніше"
        return f"🧹 видалено з файлами: {name}{note}"
    return f"🧹 торент прибрано, файли лишились: {name}"
