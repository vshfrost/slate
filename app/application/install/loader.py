"""Лоадер кроку `slate install` у терміналі."""

from typing import Literal, Protocol, TextIO

Status = Literal["готово", "пропущено", "помилка"]


class StepLoader(Protocol):
    def begin(self, label: str) -> None: ...

    def finish(self, label: str, status: Status) -> None: ...

    def close(self) -> None: ...


class TerminalLoader:
    """Анімований рядок «⠋ [3/11] FFmpeg», після кроку — один рядок з результатом."""

    def __init__(self, stream: TextIO, *, interval: float | None = 0.1) -> None:
        raise NotImplementedError

    def tick(self) -> None:
        raise NotImplementedError

    def begin(self, label: str) -> None:
        raise NotImplementedError

    def finish(self, label: str, status: Status) -> None:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError


def loader_for(stream: TextIO, term: str | None) -> StepLoader | None:
    """Лоадер лише для справжнього терміналу; файл, pipe і TERM=dumb — None."""
    raise NotImplementedError
