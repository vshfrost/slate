"""Лоадер кроку `slate install` у терміналі."""

import threading
from typing import Literal, Protocol, TextIO

Status = Literal["готово", "пропущено", "помилка"]


class StepLoader(Protocol):
    def begin(self, label: str) -> None: ...

    def finish(self, label: str, status: Status) -> None: ...

    def close(self) -> None: ...


_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
_CLEAR_LINE = "\r\x1b[2K"
_HIDE_CURSOR = "\x1b[?25l"
_SHOW_CURSOR = "\x1b[?25h"


class TerminalLoader:
    """Анімований рядок «⠋ [3/11] FFmpeg», після кроку — один рядок з результатом."""

    def __init__(self, stream: TextIO, *, interval: float | None = 0.1) -> None:
        self._stream = stream
        self._interval = interval
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._label: str | None = None
        self._frame = 0
        self._cursor_hidden = False

    def tick(self) -> None:
        with self._lock:
            if self._label is not None:
                self._draw()

    def begin(self, label: str) -> None:
        with self._lock:
            if not self._cursor_hidden:
                self._stream.write(_HIDE_CURSOR)
                self._cursor_hidden = True
            self._label = label
            self._draw()
        if self._interval is not None and self._thread is None:
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._animate, args=(self._interval,), daemon=True
            )
            self._thread.start()

    def finish(self, label: str, status: Status) -> None:
        with self._lock:
            self._label = None
            self._stream.write(f"{_CLEAR_LINE}{label}: {status}\n")
            self._stream.flush()

    def close(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join()
        with self._lock:
            if self._label is not None:
                self._stream.write(_CLEAR_LINE)
                self._label = None
            if self._cursor_hidden:
                self._stream.write(_SHOW_CURSOR)
                self._cursor_hidden = False
            self._stream.flush()

    def _draw(self) -> None:
        frame = _FRAMES[self._frame % len(_FRAMES)]
        self._frame += 1
        self._stream.write(f"{_CLEAR_LINE}{frame} {self._label}")
        self._stream.flush()

    def _animate(self, interval: float) -> None:
        while not self._stop.wait(interval):
            self.tick()


def loader_for(stream: TextIO, term: str | None) -> StepLoader | None:
    """Лоадер лише для справжнього терміналу; файл, pipe і TERM=dumb — None."""
    if not stream.isatty() or term in (None, "", "dumb"):
        return None
    return TerminalLoader(stream)
