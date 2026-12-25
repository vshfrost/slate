"""Клавіша Esc і стан термінала під час питання «так/ні» (read_answer)."""

import contextlib
import io
import os
import pty
import termios
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest

from infrastructure.setup.keys import ESCAPE, read_answer


def later(action: Callable[[], object]) -> None:
    """Дія, коли читання вже почалося й термінал перейшов у режим по клавішах."""
    threading.Timer(0.3, action).start()


@contextmanager
def terminal() -> Iterator[tuple[int, int]]:
    """Пара «клавіатура — термінал»: у `master` пишемо натиснуте, термінал — `slave`."""
    master, slave = pty.openpty()
    try:
        yield master, slave
    finally:
        for fd in (master, slave):
            with contextlib.suppress(OSError):
                os.close(fd)


def test_enter_gives_empty_answer() -> None:
    with terminal() as (master, slave):
        os.write(master, b"\r")
        assert read_answer("Питання? ", fd=slave, out=io.StringIO()) == ""


def test_typed_letters_come_back_without_enter_char() -> None:
    with terminal() as (master, slave):
        os.write(master, b"yes\r")
        assert read_answer("Питання? ", fd=slave, out=io.StringIO()) == "yes"


def test_lone_esc_answers_at_once_without_enter() -> None:
    with terminal() as (master, slave):
        os.write(master, b"\x1b")
        assert read_answer("Питання? ", fd=slave, out=io.StringIO()) == ESCAPE


@pytest.mark.parametrize(
    "keys",
    [
        b"\x1b[A\r",
        b"\x1b[B\r",
        b"\x1b[C\x1b[D\r",
        b"\x1bOA\r",
        b"\x1b[3~\r",
        b"\x1b[1;5C\r",
    ],
    ids=["вгору", "вниз", "вправо-вліво", "SS3-вгору", "Delete", "Ctrl+вправо"],
)
def test_arrows_and_other_escape_sequences_are_not_esc(keys: bytes) -> None:
    with terminal() as (master, slave):
        os.write(master, keys)
        assert read_answer("Питання? ", fd=slave, out=io.StringIO()) == ""


def test_arrow_between_letters_is_dropped() -> None:
    with terminal() as (master, slave):
        os.write(master, b"y\x1b[Aes\r")
        assert read_answer("Питання? ", fd=slave, out=io.StringIO()) == "yes"


def test_backspace_removes_last_letter() -> None:
    with terminal() as (master, slave):
        os.write(master, b"yx\x7f\r")
        assert read_answer("Питання? ", fd=slave, out=io.StringIO()) == "y"


def test_question_is_shown_before_waiting() -> None:
    shown = io.StringIO()
    with terminal() as (master, slave):
        os.write(master, b"\r")
        read_answer("Питання? [Y/n, Esc — ні]: ", fd=slave, out=shown)
    assert shown.getvalue().startswith("Питання? [Y/n, Esc — ні]: ")


def test_terminal_is_back_to_normal_after_answer() -> None:
    with terminal() as (master, slave):
        before = termios.tcgetattr(slave)
        os.write(master, b"\x1b")
        read_answer("Питання? ", fd=slave, out=io.StringIO())
        assert termios.tcgetattr(slave) == before


def test_ctrl_c_raises_and_terminal_is_back_to_normal() -> None:
    with terminal() as (master, slave):
        before = termios.tcgetattr(slave)
        later(lambda: os.write(master, b"\x03"))
        with pytest.raises(KeyboardInterrupt):
            read_answer("Питання? ", fd=slave, out=io.StringIO())
        assert termios.tcgetattr(slave) == before


def test_terminal_closed_while_waiting_raises_eof() -> None:
    with terminal() as (master, slave):
        later(lambda: os.close(master))
        with pytest.raises(EOFError):
            read_answer("Питання? ", fd=slave, out=io.StringIO())


def test_failure_while_waiting_leaves_terminal_normal() -> None:
    class OutputBroke(Exception):
        pass

    class Broken(io.StringIO):
        def write(self, text: str) -> int:
            if text == "y":  # відлуння першої літери
                raise OutputBroke("збій виводу")
            return super().write(text)

    with terminal() as (master, slave):
        before = termios.tcgetattr(slave)
        os.write(master, b"y\r")
        with pytest.raises(OutputBroke):
            read_answer("Питання? ", fd=slave, out=Broken())
        assert termios.tcgetattr(slave) == before


def test_not_a_terminal_reads_a_line_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("yes\n"))
    assert read_answer("Питання? ", out=io.StringIO()) == "yes"


def test_not_a_terminal_without_answer_is_empty_enter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert read_answer("Питання? ", out=io.StringIO()) == ""
