"""Відповідь «так/ні» з клавіатури: Esc — окрема клавіша, а не початок послідовності стрілки."""

import contextlib
import os
import select
import sys
import termios
from collections.abc import Iterator
from typing import IO

ESCAPE = "\x1b"  # що повертає `read_answer`, коли натиснуто саму Esc
# Що повертає `read_key` замість літери.
UP, DOWN, ENTER, OTHER = "up", "down", "enter", ""

# Після Esc решта послідовності (стрілки, Delete…) надходить разом із нею; тиша довше — це сама Esc.
_SEQUENCE_WAIT = 0.05
_BACKSPACE = {"\x7f", "\x08"}
_CSI_FINAL = range(0x40, 0x7F)  # кінцевий байт CSI-послідовності
_UTF8_MAX = 4  # довжина найдовшої літери UTF-8


def _is_terminal(fd: int) -> bool:
    return os.isatty(fd)


def _byte(fd: int) -> bytes:
    try:
        data = os.read(fd, 1)
    except OSError as error:  # термінал закрито (EIO)
        raise EOFError from error
    if not data:
        raise EOFError
    return data


def _skip_sequence(fd: int) -> None:
    """Проковтує решту послідовності після Esc (`ESC [ … літера`, `ESC O літера`, `ESC клавіша`)."""
    if not select.select([fd], [], [], _SEQUENCE_WAIT)[0]:
        return
    kind = _byte(fd)
    if kind == b"[":
        while True:
            final = _byte(fd)[0]
            if final in _CSI_FINAL:
                return
    if kind == b"O":
        _byte(fd)


def _read_keys(fd: int, out: IO[str]) -> str:
    typed: list[str] = []
    pending = b""
    while True:
        data = _byte(fd)
        if data == b"\x1b":
            if not select.select([fd], [], [], _SEQUENCE_WAIT)[0]:
                out.write("\n")
                out.flush()
                return ESCAPE
            _skip_sequence(fd)
            continue
        if data in (b"\r", b"\n"):
            out.write("\n")
            out.flush()
            return "".join(typed)
        if data == b"\x03":
            raise KeyboardInterrupt
        if data == b"\x04" and not typed:
            raise EOFError
        pending += data
        try:
            char = pending.decode()
        except UnicodeDecodeError:
            if len(pending) < _UTF8_MAX:  # літера з кількох байтів ще не прийшла вся
                continue
            pending = b""
            continue
        pending = b""
        if char in _BACKSPACE:
            if typed:
                typed.pop()
                out.write("\b \b")
                out.flush()
        elif char.isprintable():
            typed.append(char)
            out.write(char)
            out.flush()


def read_answer(
    question: str, *, fd: int | None = None, out: IO[str] | None = None
) -> str:
    """Читає відповідь; сама Esc → `ESCAPE` одразу, без Enter.

    Не термінал (канал, файл) — звичайний рядок, як `input`. Термінал після читання завжди в початковому стані.
    """
    shown = out or sys.stdout
    if fd is None:
        try:
            fd = sys.stdin.fileno()
        except OSError, ValueError:
            return input(question)
    if not _is_terminal(fd):
        return input(question)
    saved = termios.tcgetattr(fd)
    raw = termios.tcgetattr(fd)
    raw[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
    raw[6][termios.VMIN] = 1
    raw[6][termios.VTIME] = 0
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, raw)
        shown.write(question)
        shown.flush()
        return _read_keys(fd, shown)
    finally:
        # Термінал закрито (обрив зв'язку) — відновлювати вже нічого.
        with contextlib.suppress(termios.error):
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)


@contextlib.contextmanager
def raw_terminal(fd: int) -> Iterator[None]:
    """Клавіші приходять по одній, без відлуння й без обробки Ctrl+C; після блоку термінал як був."""
    saved = termios.tcgetattr(fd)
    raw = termios.tcgetattr(fd)
    raw[3] &= ~(termios.ICANON | termios.ECHO | termios.ISIG)
    raw[6][termios.VMIN] = 1
    raw[6][termios.VTIME] = 0
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, raw)
        yield
    finally:
        # Термінал закрито (обрив зв'язку) — відновлювати вже нічого.
        with contextlib.suppress(termios.error):
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def read_key(fd: int) -> str:
    """Одна клавіша: `UP`, `DOWN`, `ENTER`, літера чи пробіл; решта (інші стрілки, Esc, службові) — `OTHER`."""
    data = _byte(fd)
    if data == b"\x03":
        raise KeyboardInterrupt
    if data == b"\x04":
        raise EOFError
    if data in (b"\r", b"\n"):
        return ENTER
    if data != b"\x1b":
        return data.decode(errors="ignore") if data.isascii() else OTHER
    if not select.select([fd], [], [], _SEQUENCE_WAIT)[0]:
        return OTHER
    kind = _byte(fd)
    if kind not in (b"[", b"O"):
        return OTHER
    body = b""
    while True:
        part = _byte(fd)
        body += part
        if part[0] in _CSI_FINAL:
            break
    return {b"A": UP, b"B": DOWN}.get(body, OTHER)
