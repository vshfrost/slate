"""Тексти листа очікування. Посилань тут нема."""

from collections.abc import Sequence

from application.ports.messenger import Button, OutgoingMessage
from application.ports.waitlist import WaitEntry
from domain.identity.access import Action

TITLE = "⏳ Чекаємо"
LIST_TITLE = "⏳ Лист очікування"
EMPTY = "Лист очікування порожній."
UNKNOWN_WORK = "Каталог не знає такого твору — у лист не додано."
CATALOG_DOWN = "Каталог не відповідає — у лист не додано. Спробуй пізніше."
GONE = "Цього вже нема в листі."
STALE = "Пропозиція застаріла. Список: /wait"
# notificator: до 5 рядків по 3 кнопки, тож «🗑» вистачає на 15 тайтлів.
SHOWN = 15
_PER_ROW = 3
_NAME = 120


def label(entry: WaitEntry) -> str:
    """«Назва (2024), сезон 2»."""
    name = entry.name if len(entry.name) <= _NAME else entry.name[: _NAME - 1] + "…"
    year = "" if entry.year is None else f" ({entry.year})"
    season = "" if entry.season is None else f", сезон {entry.season}"
    return f"{name}{year}{season}"


def message(text: str) -> OutgoingMessage:
    return OutgoingMessage(title=TITLE, text=text)


def added(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Додано в лист очікування: {label(entry)}\nСписок: /wait")


def already(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Вже чекаємо: {label(entry)}")


def keeping(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Чекаємо далі: {label(entry)}")


def listing(entries: Sequence[WaitEntry]) -> OutgoingMessage:
    shown = entries[:SHOWN]
    lines = [
        f"{n}. {label(e)} · {'фільм' if e.kind == 'movie' else 'серіал'}"
        for n, e in enumerate(shown, 1)
    ]
    if len(entries) > len(shown):
        lines.append(f"… і ще {len(entries) - len(shown)}")
    buttons = [
        Button(f"🗑 {n}", Action.UNWAIT, {"w": e.id.hex}) for n, e in enumerate(shown, 1)
    ]
    return OutgoingMessage(
        title=LIST_TITLE,
        text="\n".join(lines) or EMPTY,
        buttons=tuple(
            tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
        ),
    )


def removed(entry: WaitEntry) -> OutgoingMessage:
    return OutgoingMessage(title=LIST_TITLE, text=f"🗑 Прибрано з листа: {label(entry)}")


def gone() -> OutgoingMessage:
    return OutgoingMessage(title=LIST_TITLE, text=GONE)


def offer(
    entry: WaitEntry, offer_id: str, icons: Sequence[str], lines: Sequence[str]
) -> OutgoingMessage:
    """Повідомлення про роздачу: по рядку кнопок на кожну пропозицію."""
    args: dict[str, str | int] = {"w": entry.id.hex, "o": offer_id}
    rows = [
        (
            Button(f"{icon} стрімити", Action.WAIT_STREAM, {**args, "n": n}),
            Button(f"{icon} скачати", Action.WAIT_DOWNLOAD, {**args, "n": n}),
        )
        for n, icon in enumerate(icons, 1)
    ]
    keep = (Button("⏳ Ще чекаємо", Action.WAIT_KEEP, args),)
    return OutgoingMessage(
        title=f"🎬 {label(entry)}: зʼявилась роздача",
        text="\n".join(lines),
        buttons=(*rows, keep),
    )
