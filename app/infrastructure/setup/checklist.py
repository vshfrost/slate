"""Список з позначками в терміналі: стрілки рухають, пробіл ставить чи знімає позначку, Enter підтверджує."""

import os
import sys
from collections.abc import Sequence
from typing import IO

from application.ports.setup import ChecklistResult, ChecklistRow
from infrastructure.setup.keys import DOWN, ENTER, UP, raw_terminal, read_key

_HINT = "↑↓ — рух, пробіл — позначити, Enter — підтвердити, Ctrl+C — скасувати"
_NAME_WIDTH = 15
_DEFAULT_WIDTH = 80
_UP_LINES = "\x1b[{}A"
_CLEAR_BELOW = "\x1b[J"


def _width(fd: int) -> int:
    try:
        columns = os.get_terminal_size(fd).columns
    except OSError:
        return _DEFAULT_WIDTH
    return columns or _DEFAULT_WIDTH


def _frame(
    heading: str,
    rows: Sequence[ChecklistRow],
    marks: Sequence[bool],
    actions: Sequence[str],
    cursor: int,
) -> list[str]:
    lines = [heading, _HINT]
    for index, row in enumerate(rows):
        pointer = ">" if index == cursor else " "
        mark = "x" if marks[index] else " "
        lines.append(
            f"{pointer} [{mark}] {row.label:<{_NAME_WIDTH}}{row.note}".rstrip()
        )
    for index, label in enumerate(actions, len(rows)):
        lines.append(f"{'>' if index == cursor else ' '} {label}")
    return lines


def read_checklist(
    heading: str,
    rows: Sequence[ChecklistRow],
    actions: Sequence[str] = (),
    *,
    fd: int | None = None,
    out: IO[str] | None = None,
) -> ChecklistResult | None:
    """Список, у якому людина рухається стрілками. Не термінал → `None`: тоді питати рядками.

    Enter на звичайному рядку підтверджує вибір; Enter на додатковому рядку (`actions`) повертає його номер.
    Ctrl+C → `KeyboardInterrupt`; термінал після виходу завжди в початковому стані.
    """
    shown = out or sys.stdout
    if fd is None:
        try:
            fd = sys.stdin.fileno()
        except OSError, ValueError:
            return None
    if not os.isatty(fd):
        return None
    marks = [row.marked for row in rows]
    total = len(rows) + len(actions)
    cursor = 0
    drawn = 0
    with raw_terminal(fd):
        while True:
            if drawn:
                shown.write(_UP_LINES.format(drawn) + "\r" + _CLEAR_BELOW)
            # Рядок, що переноситься, зламав би підрахунок рядків для перемальовування.
            width = _width(fd) - 1
            lines = [
                line[:width] for line in _frame(heading, rows, marks, actions, cursor)
            ]
            shown.write("\n".join(lines) + "\n")
            shown.flush()
            drawn = len(lines)
            key = read_key(fd)
            if key == UP:
                cursor = (cursor - 1) % total
            elif key == DOWN:
                cursor = (cursor + 1) % total
            elif key == " " and cursor < len(rows) and not rows[cursor].fixed:
                marks[cursor] = not marks[cursor]
            elif key == ENTER:
                action = cursor - len(rows) if cursor >= len(rows) else None
                return ChecklistResult(tuple(marks), action)
