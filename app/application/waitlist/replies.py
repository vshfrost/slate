"""Тексти листа очікування. Посилань тут нема."""

from collections.abc import Sequence

from application.ports.media import TitleMatch
from application.ports.messenger import (
    Button,
    NoticeKind,
    OutgoingMessage,
    Subject,
    SubjectKind,
)
from application.ports.waitlist import Auto, WaitEntry
from application.search.replies import STREAM_MARK
from domain.identity.access import Action
from domain.identity.ids import UserId

TITLE = "⏳ Чекаємо"
LIST_TITLE = "⏳ Лист очікування"
EMPTY = "Лист очікування порожній."
UNKNOWN_WORK = "Каталог не знає такого твору — у лист не додано."
CATALOG_DOWN = "Каталог не відповідає — у лист не додано. Спробуй пізніше."
NOT_ADDED = "Добре, у лист не додано."
CHOOSE = "Точного збігу нема. Який твір чекаємо?"
GONE = "Цього вже нема в листі."
BUSY = "Інша заміна ще триває"
STALE = "Пропозиція застаріла. Список: /wait"
STALE_LINE = "Пропозиція застаріла"
CONDITIONS = (
    "Умови змінюються на борді: розділ «Лист очікування», картка тайтла, «Умови». "
    "У Telegram умови не редагуються."
)
# Ліміт клавіатури: до 5 рядків по 3 кнопки, тож «🗑» вистачає на 15 тайтлів.
SHOWN = 15
_PER_ROW = 3
_NAME = 120
_ARG_NAME = 40
CHOICES = 4  # варіантів у питанні; з «Жоден» — 5 рядків кнопок


def label(entry: WaitEntry) -> str:
    """«Назва (2024), сезон 2»."""
    name = entry.name if len(entry.name) <= _NAME else entry.name[: _NAME - 1] + "…"
    year = "" if entry.year is None else f" ({entry.year})"
    season = "" if entry.season is None else f", сезон {entry.season}"
    return f"{name}{year}{season}"


def message(text: str) -> OutgoingMessage:
    return OutgoingMessage(title=TITLE, text=text)


def _named(match: TitleMatch) -> str:
    return match.title if match.year is None else f"{match.title} ({match.year})"


def _args(match: TitleMatch, user_id: UserId) -> dict[str, str | int]:
    """Дані кнопки: твір і той, хто тиснув «⏳ Чекати» — відповідає лише він."""
    return {
        "t": match.tmdb_id,
        "k": match.kind,
        "n": match.title[:_ARG_NAME],
        "u": str(user_id),
    }


def confirm(match: TitleMatch, season: int | None, user_id: UserId) -> OutgoingMessage:
    """«Це той фільм?» з постером; серіал називає сезон, якого чекаємо."""
    lines = [_named(match)]
    if season is not None:
        lines.append(f"Чекаємо сезон {season}")
    lines.append("Це той фільм?" if match.kind == "movie" else "Це той серіал?")
    args = _args(match, user_id)
    return OutgoingMessage(
        title=TITLE,
        text="\n".join(lines),
        image=match.poster,
        local=True,
        buttons=(
            (
                Button("Так", Action.WAIT_ADD, args),
                Button("Ні", Action.WAIT_NONE, {"u": str(user_id)}),
            ),
        ),
    )


def choose(found: Sequence[TitleMatch], user_id: UserId) -> OutgoingMessage:
    """Варіанти з роками й «Жоден»: вибір варіанта — підтвердження."""
    rows = [
        (Button(_named(match), Action.WAIT_ADD, _args(match, user_id)),)
        for match in found
    ]
    none = (Button("Жоден", Action.WAIT_NONE, {"u": str(user_id)}),)
    return OutgoingMessage(title=TITLE, text=CHOOSE, buttons=(*rows, none), local=True)


def added(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Додано в лист очікування: {label(entry)}\nСписок: /wait")


def already(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Вже чекаємо: {label(entry)}")


def keeping(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Чекаємо далі: {label(entry)}")


def decided(known: str) -> OutgoingMessage:
    """Дію вже закрито (в іншому каналі чи раніше): що вирішено."""
    return message(f"Вже вирішено: {known}")


def retrying(entry: WaitEntry) -> OutgoingMessage:
    return message(f"Перевіряю знову: {label(entry)}")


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
        local=True,
    )


def removed(entry: WaitEntry) -> OutgoingMessage:
    return OutgoingMessage(title=LIST_TITLE, text=f"🗑 Прибрано з листа: {label(entry)}")


def gone() -> OutgoingMessage:
    return OutgoingMessage(title=LIST_TITLE, text=GONE)


def offer(
    entry: WaitEntry, offer_id: str, marks: Sequence[str], lines: Sequence[str]
) -> OutgoingMessage:
    """Повідомлення про роздачі: рядки видачі пошуку й по кнопці з номером на кожну ▶️ чи ⬇️ (`marks` за номерами)."""
    args: dict[str, str | int] = {"w": entry.id.hex, "o": offer_id}
    picks = [
        Button(
            str(n),
            Action.WAIT_STREAM if mark == STREAM_MARK else Action.WAIT_DOWNLOAD,
            {**args, "n": n},
        )
        for n, mark in enumerate(marks, 1)
    ]
    keep = (Button("⏳ Ще чекаємо", Action.WAIT_KEEP, args),)
    return OutgoingMessage(
        title=f"🎬 {label(entry)}: зʼявилась роздача",
        text="\n".join(lines),
        buttons=(
            *(tuple(picks[i : i + _PER_ROW]) for i in range(0, len(picks), _PER_ROW)),
            keep,
        ),
        subject=Subject(SubjectKind.WAITLIST, entry.id.hex),
        notice=NoticeKind.FOUND,
    )


def auto_added(entry: WaitEntry, auto: Auto) -> OutgoingMessage:
    """Роздачу додано само: якість, спосіб, скільки було інших варіантів і питання, чи стежити далі."""
    how = "▶️ стрім" if auto.method == "stream" else "⬇️ скачування"
    lines = [f"Додано: {auto.quality} · {how}"]
    if auto.others:
        lines.append(f"Інших варіантів: {auto.others}")
    lines.append("Стежити за кращою роздачею далі?")
    args: dict[str, str | int] = {"w": entry.id.hex}
    return OutgoingMessage(
        title=f"🎬 {label(entry)}: додано",
        text="\n".join(lines),
        buttons=(
            (
                Button("Стежити далі", Action.WAIT_FOLLOW, args),
                Button("Припинити стеження", Action.WAIT_STOP, args),
            ),
        ),
        subject=Subject(SubjectKind.WAITLIST, entry.id.hex),
        notice=NoticeKind.ADDED,
        mention=entry.user_id,
    )


def not_added(entry: WaitEntry, reason: str) -> OutgoingMessage:
    """Автододавання не вдалося: причина й «Повторити» та «Змінити умови»; запис лишається в листі."""
    args: dict[str, str | int] = {"w": entry.id.hex}
    return OutgoingMessage(
        title=f"🎬 {label(entry)}: не додано",
        text=reason,
        buttons=(
            (
                Button("Повторити", Action.WAIT_RETRY, args),
                Button("Змінити умови", Action.WAIT_CONDITIONS, args),
            ),
        ),
        subject=Subject(SubjectKind.WAITLIST, entry.id.hex),
        notice=NoticeKind.ADD_FAILED,
        mention=entry.user_id,
    )


def no_space(entry: WaitEntry, text: str) -> OutgoingMessage:
    """Для кращої версії бракує місця: що додано натомість і скільки бракує."""
    return OutgoingMessage(
        title=f"🎬 {label(entry)}: бракує місця",
        text=text,
        subject=Subject(SubjectKind.WAITLIST, entry.id.hex),
        notice=NoticeKind.NO_SPACE,
        mention=entry.user_id,
    )
