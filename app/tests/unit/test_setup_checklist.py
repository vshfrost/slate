"""Список з позначками в терміналі (read_checklist): стрілки, пробіл, Enter, Ctrl+C, не термінал."""

import contextlib
import io
import os
import pty
import termios
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest

from application.ports.setup import ChecklistResult, ChecklistRow
from infrastructure.setup.checklist import read_checklist

UP, DOWN = b"\x1b[A", b"\x1b[B"
ROWS = (
    ChecklistRow("NoNaMe Club", "фільми й серіали", marked=True),
    ChecklistRow("Knaben", "пошук по багатьох трекерах", marked=True),
    ChecklistRow("Nyaa.si", "аніме, субтитри"),
    ChecklistRow("1337x", "вже додано деінде", marked=True, fixed=True),
)
ACTIONS = ("Усі публічні трекери", "Пошук за назвою")


_timers: list[threading.Timer] = []


def later(action: Callable[[], object]) -> None:
    timer = threading.Timer(0.3, action)
    _timers.append(timer)
    timer.start()


@contextmanager
def terminal() -> Iterator[tuple[int, int]]:
    master, slave = pty.openpty()
    try:
        yield master, slave
    finally:
        # Запізнілий таймер не мусить писати чи закривати вже чужий дескриптор.
        for timer in _timers:
            timer.cancel()
            timer.join()
        _timers.clear()
        for fd in (master, slave):
            with contextlib.suppress(OSError):
                os.close(fd)


def pick(
    keys: bytes, rows: tuple[ChecklistRow, ...] = ROWS
) -> tuple[ChecklistResult | None, str]:
    shown = io.StringIO()
    with terminal() as (master, slave):
        os.write(master, keys)
        result = read_checklist("Де шукати?", rows, ACTIONS, fd=slave, out=shown)
    return result, shown.getvalue()


def last_line(screen: str, name: str) -> str:
    return [line for line in screen.splitlines() if name in line][-1]


def test_enter_at_once_keeps_the_marks() -> None:
    result, _ = pick(b"\r")
    assert result == ChecklistResult((True, True, False, True), None)


def test_down_and_space_marks_the_row_and_the_screen_shows_it() -> None:
    result, screen = pick(DOWN + DOWN + b" \r")
    assert result == ChecklistResult((True, True, True, True), None)
    assert "[x]" in last_line(screen, "Nyaa.si")


def test_space_on_a_marked_row_clears_the_mark_and_the_screen_shows_it() -> None:
    result, screen = pick(b" \r")
    assert result == ChecklistResult((False, True, False, True), None)
    assert "[ ]" in last_line(screen, "NoNaMe Club")


def test_space_twice_gives_the_mark_back() -> None:
    result, _ = pick(b"  \r")
    assert result == ChecklistResult((True, True, False, True), None)


def test_up_moves_the_pointer_back() -> None:
    result, _ = pick(DOWN + DOWN + UP + b" \r")
    assert result == ChecklistResult((True, False, False, True), None)


def test_pointer_is_drawn_on_the_current_row() -> None:
    _, screen = pick(DOWN + b"\r")
    assert ">" in last_line(screen, "Knaben")
    assert ">" not in last_line(screen, "NoNaMe Club")


def test_up_from_the_first_row_goes_to_the_last_extra_row() -> None:
    result, _ = pick(UP + b"\r")
    assert result == ChecklistResult((True, True, False, True), 1)


def test_down_from_the_last_extra_row_goes_to_the_first_row() -> None:
    result, _ = pick(DOWN * 6 + b" \r")
    assert result == ChecklistResult((False, True, False, True), None)


def test_space_on_a_fixed_row_changes_nothing() -> None:
    result, _ = pick(DOWN + DOWN + DOWN + b" \r")
    assert result == ChecklistResult((True, True, False, True), None)


def test_enter_on_an_extra_row_returns_its_number() -> None:
    result, _ = pick(DOWN * 4 + b"\r")
    assert result == ChecklistResult((True, True, False, True), 0)
    result, _ = pick(DOWN * 5 + b"\r")
    assert result == ChecklistResult((True, True, False, True), 1)


def test_marks_made_before_an_extra_row_are_kept() -> None:
    result, _ = pick(DOWN + DOWN + b" " + DOWN * 2 + b"\r")
    assert result == ChecklistResult((True, True, True, True), 0)


def test_heading_rows_notes_and_extra_rows_are_shown() -> None:
    _, screen = pick(b"\r")
    for text in ("Де шукати?", "NoNaMe Club", "фільми й серіали", *ACTIONS):
        assert text in screen


def test_other_keys_and_letters_do_nothing() -> None:
    result, _ = pick(b"xyz\x1b[C\x1b[D\x1b[3~\r")
    assert result == ChecklistResult((True, True, False, True), None)


def test_ctrl_c_raises_and_terminal_is_back_to_normal() -> None:
    with terminal() as (master, slave):
        before = termios.tcgetattr(slave)
        later(lambda: os.write(master, b"\x03"))
        with pytest.raises(KeyboardInterrupt):
            read_checklist("Де шукати?", ROWS, ACTIONS, fd=slave, out=io.StringIO())
        assert termios.tcgetattr(slave) == before


def test_terminal_is_back_to_normal_after_enter() -> None:
    with terminal() as (master, slave):
        before = termios.tcgetattr(slave)
        os.write(master, b" \r")
        read_checklist("Де шукати?", ROWS, ACTIONS, fd=slave, out=io.StringIO())
        assert termios.tcgetattr(slave) == before


def test_terminal_closed_while_waiting_raises_eof_and_terminal_is_normal() -> None:
    with terminal() as (master, slave):
        before = termios.tcgetattr(slave)
        later(lambda: os.close(master))
        with pytest.raises(EOFError):
            read_checklist("Де шукати?", ROWS, ACTIONS, fd=slave, out=io.StringIO())
        assert termios.tcgetattr(slave) == before


def test_not_a_terminal_gives_none_and_reads_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stdin = io.StringIO("1\n")
    monkeypatch.setattr("sys.stdin", stdin)
    shown = io.StringIO()
    assert read_checklist("Де шукати?", ROWS, ACTIONS, out=shown) is None
    assert stdin.read() == "1\n"
    assert shown.getvalue() == ""


def test_a_pipe_is_not_a_terminal() -> None:
    read_end, write_end = os.pipe()
    try:
        assert read_checklist("Де шукати?", ROWS, ACTIONS, fd=read_end) is None
    finally:
        os.close(read_end)
        os.close(write_end)
