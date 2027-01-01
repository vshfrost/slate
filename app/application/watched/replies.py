"""Тексти `/watched` і нотаток."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import tzinfo

from application.chat.commands import FIND_BUTTON
from application.ports.messenger import Button, OutgoingMessage
from application.ports.played import Played
from domain.identity.access import Action
from domain.identity.ids import UserId

TITLE = "📜 Переглянуте"
LOG_TITLE = "🧾 Журнал додавань"
EMPTY = "Ще нічого не переглянуто."
GONE = "Цього запису вже нема."
PAGE_SIZE = 20
_GROUP = 10
# Ліміт клавіатури: до 5 рядків по 3 кнопки; під номерами лишаємо рядок гортання.
_DIRECT = 12
_PER_ROW = 3
# Сторінка з 20 записів мусить уміститися в 4096 знаків Telegram.
_TITLE, _NOTE = 55, 55

type Keyboard = tuple[tuple[Button, ...], ...]


@dataclass(frozen=True, slots=True)
class Page:
    number: int
    entries: Sequence[Played]
    more: bool  # є старіші

    @property
    def first(self) -> int:
        return (self.number - 1) * PAGE_SIZE + 1


def short(value: str, limit: int) -> str:
    value = " ".join(value.split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def name(entry: Played) -> str:
    """Фільм — «Назва (рік)», серіал — «Назва — S2 (до E5)»."""
    if entry.kind == "season":
        return f"{entry.title} — S{entry.season} (до E{entry.last_episode})"
    return f"{entry.title} ({entry.year})" if entry.year else entry.title


def listing(page: Page, zone: tzinfo) -> str:
    lines: list[str] = []
    for number, entry in enumerate(page.entries, page.first):
        when = entry.played_at.astimezone(zone).strftime("%d.%m.%Y %H:%M")
        lines.append(f"{number}. {short(name(entry), _TITLE)}")
        lines.append(f"   {when}")
        if entry.note:
            lines.append(f"   📝 {short(entry.note, _NOTE)}")
    return "\n".join(lines) or EMPTY


def _rows(buttons: list[Button]) -> Keyboard:
    return tuple(
        tuple(buttons[i : i + _PER_ROW]) for i in range(0, len(buttons), _PER_ROW)
    )


def keyboard(page: Page, message_id: str, *, group: int | None = None) -> Keyboard:
    """`group` — відкрита десятка номерів, коли всі кнопки нотаток не вміщуються."""
    first = page.first
    here: Mapping[str, str | int] = {"p": page.number, "m": message_id}
    notes = [
        Button(f"📝 {number}", Action.NOTE, {"v": entry.id.hex})
        for number, entry in enumerate(page.entries, first)
    ]
    if group is not None and len(notes) > _DIRECT:
        chosen = notes[group * _GROUP : (group + 1) * _GROUP]
        return (*_rows(chosen), (Button("↩️", Action.WATCHED, here),))
    rows: Keyboard = ()
    if len(notes) <= _DIRECT:
        rows = _rows(notes)
    else:
        rows = _rows(
            [
                Button(
                    f"📝 нотатка {first + start}–{first + min(start + _GROUP, len(notes)) - 1}",
                    Action.NOTE,
                    {"g": start // _GROUP, **here},
                )
                for start in range(0, len(notes), _GROUP)
            ]
        )
    arrows: list[Button] = []
    if page.number > 1:
        arrows.append(Button("◀️", Action.WATCHED, {**here, "p": page.number - 1}))
    if page.more:
        arrows.append(Button("▶️", Action.WATCHED, {**here, "p": page.number + 1}))
    return (*rows, tuple(arrows)) if arrows else rows


def message(text: str, title: str = TITLE, *, local: bool = False) -> OutgoingMessage:
    return OutgoingMessage(title=title, text=text, local=local)


def answer(text: str) -> OutgoingMessage:
    """Відповідь на запитання про нотатку: повертає кнопки під полем вводу, які те запитання прибрало."""
    return OutgoingMessage(title=TITLE, text=text, keyboard_button=FIND_BUTTON)


def note_question(title: str, user_id: UserId) -> OutgoingMessage:
    return OutgoingMessage(
        title=TITLE,
        text=f"Напиши нотатку до «{short(title, _TITLE)}» відповіддю.",
        mention=user_id,
        local=True,
    )


def noted(title: str) -> str:
    return f"📝 нотатку записано: {short(title, _TITLE)}"
